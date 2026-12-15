'use strict';
const {randomUUID,randomInt}=require('node:crypto');

// Only fixed action names leave this module. Never use a page-supplied label as an instruction.
const actions={
    displayName:'Filled the display name', password:'Filled a password', code:'Filled a verification code', account:'Filled account details',
    protected:'Filled a sensitive field', field:'Filled a field', persona:'Filled the persona',
    message:'Filled a message', search:'Filled a search query', login:'Clicked sign in',
    submit:'Clicked submit', save:'Clicked save', click:'Clicked the page', back:'Went back', scroll:'Scrolled'
};
const shareable=new Set(['displayName','persona','message','search']);
const normalize=s=>s.normalize('NFKC').toLowerCase().replace(/[\s\u200b-\u200d]/gu,'');

// Session-only rolling fingerprints for detecting literal echoes in page text and fields.
// A collision fails closed. Neither keys nor fingerprints are serialized.
function fingerprints(){
    const base=randomInt(65537,0x3fffffff)|1;
    function stamp(s){
        let h=0;
        for(let i=0;i<s.length;i++)h=(Math.imul(h,base)+s.charCodeAt(i))|0;
        return h;
    }
    function matches(text,items){
        const s=normalize(text);
        const groups=new Map();
        for(const {length,hash} of items){
            if(!length || length>s.length)continue;
            if(!groups.has(length))groups.set(length,new Set());
            groups.get(length).add(hash);
        }
        for(const [length,hashes] of groups){
            let power=1;
            for(let i=0;i<length;i++)power=Math.imul(power,base);
            let h=stamp(s.slice(0,length));
            if(hashes.has(h))return true;
            for(let i=length;i<s.length;i++){
                h=(Math.imul(h,base)+s.charCodeAt(i)-Math.imul(power,s.charCodeAt(i-length)))|0;
                if(hashes.has(h))return true;
            }
        }
        return false;
    }
    return {matches,make(value){
        const s=normalize(value);
        return {length:s.length,hash:stamp(s)};
    }};
}

function privateTakeover(page,inspectPage){
    const guard=fingerprints(), hidden=[], entries=[];
    let target,review,started=false,reason='protected';
    function record(kind,value){
        review=null;
        const entry={kind};
        if(value){
            entry.print=guard.make(value);
            if(shareable.has(kind) && value.length<=300)entry.value=value;
        }
        entries.push(entry);
        if(entries.length>30){
            const old=entries.shift();
            if(old.print)hidden.push(old.print);
        }
    }
    // Keep fingerprints in the worker. Only field indices are returned to page code.
    async function maskFields(fields){
        if(!hidden.length)return [];
        const values=await fields.evaluateAll(list=>list.map(el=>el.isContentEditable?el.innerText:el.value||''));
        return values.flatMap((value,i)=>guard.matches(value,hidden)?[i]:[]);
    }
    async function safe(extra=[],snapshot){
        if(!started)return true;
        const checks=hidden.concat(extra);
        try{
            const before=page.url();
            const body=await page.locator('input,textarea,[contenteditable]').evaluateAll(inspectPage,{handoff:true});
            if(!body || before!==page.url()){reason='stale';return false}
            if(body.reason){reason=body.reason;return false}
            if(typeof body.content!=='string'){reason='unavailable';return false}
            if(checks.length && guard.matches(body.content+'\n'+JSON.stringify(snapshot||{}),checks)){
                reason='exposed';return false;
            }
            return true;
        }catch{reason='unavailable';return false}
    }
    return {
        safe,
        get reason(){return reason},
        get maskFields(){return hidden.length?maskFields:undefined},
        begin(){started=true;target=review=null},
        async field(){
            target=null;
            const url=page.url();
            if(!url.startsWith('https://'))return {error:'https'};
            const element=await page.locator('textarea:focus,input:focus,[contenteditable]:not([contenteditable=false]):focus').elementHandle({timeout:800}).catch(()=>null);
            if(!element || !await element.isEditable())return {error:'field'};
            const kind=await element.evaluate(inspectPage,{privateField:true});
            if(!kind || page.url()!==url)return {error:'field'};
            target={element,url,kind,id:randomUUID()};
            return {kind,id:target.id,origin:new URL(url).origin};
        },
        async fill(data){
            const current=target;
            target=null;
            if(!current || current.id!==data.id || typeof data.text!=='string'||data.text.length>2000)return {error:'field'};
            const {element,url,kind}=current;
            const actual=await element.evaluate(inspectPage,{privateField:true,text:data.text});
            if(!actual || page.url()!==url || (actual!==kind && actual!=='protected'))return {error:'field'};
            const print=guard.make(data.text);
            try{await element.fill(data.text,{timeout:2000})}
            catch{hidden.push(print);return {error:'field'}}
            record(actual,data.text);
        },
        async click(x,y){
            const kind=await page.evaluate(({x,y})=>{
                const el=document.elementFromPoint(x,y)?.closest('button,a,input[type=submit],[role=button]');
                const text=(el?.innerText||el?.value||el?.getAttribute('aria-label')||'').trim();
                if(/^(登录|登入|ログイン|sign in|log in|login)$/i.test(text))return 'login';
                if(/^(保存|save)$/i.test(text))return 'save';
                if(/^(提交|送信|submit)$/i.test(text))return 'submit';
                return 'click';
            },{x,y});
            await page.mouse.click(x,y);
            record(['login','save','submit'].includes(kind)?kind:'click');
        },
        record,
        preview(){
            review={id:randomUUID(),url:page.url()};
            return {id:review.id,entries:entries.map(({kind,value})=>({kind,value}))};
        },
        async finish(data){
            reason='stale';
            if(!review || review.id!==data.id || review.url!==page.url() ||
                !Array.isArray(data.choices)||data.choices.length!==entries.length)return null;
            const summary=[],exclude=[],shared=[];
            let budget=900;
            entries.forEach(({kind,value,print},i)=>{
                const choice=data.choices[i];
                const share=choice===2 && value && value.length<=budget;
                if(share){budget-=value.length;shared.push(value)}
                else if(print)exclude.push(print);
                if(choice===1 || choice===2)summary.push(actions[kind]+(share?' '+JSON.stringify(value).replaceAll('[','\\u005b').replaceAll(']','\\u005d'):''));
            });
            if(shared.some(value=>guard.matches(value,hidden.concat(exclude)))){reason='overlap';return null}
            if(!await safe(exclude) || page.url()!==review.url)return null;
            hidden.push(...exclude);
            entries.length=0;
            target=review=null;
            return summary.join('. ') || 'Control returned.';
        }
    };
}
module.exports={privateTakeover};
