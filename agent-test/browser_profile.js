'use strict';
const {createHash}=require('node:crypto');

// The web process holds the key. Never put storageState in agent state or model input.
module.exports=function browserProfile(job,base,warn){
    let privateMode=false;
    let enabled=!!(job.id && job.step_token), page, timer, saving, dirty=false, hash='', visit='';
    async function call(action,extra={}){
        const response=await fetch(base+'/api/agent/profile',{
            method:'POST',redirect:'error',signal:AbortSignal.timeout(3500),
            headers:{'Content-Type':'application/json',Cookie:job.cookie},
            body:JSON.stringify({char_id:job.char_id,step_token:job.step_token,action,...extra})
        });
        if(!response.ok)throw Error('Profile unavailable');
        return response.json();
    }
    async function flush(){
        while(dirty){
            dirty=false;
            try{
                const state=await page.context().storageState({indexedDB:true});
                const digest=createHash('sha256').update(JSON.stringify(state)).digest('hex');
                const url=privateMode?'':page.url(), title=privateMode?'':await page.title().catch(()=>'');
                const key=JSON.stringify([url,title]);
                if(hash===digest && key===visit)continue;
                await call('save',{state:hash===digest?null:state,url,title});
                hash=digest;
                visit=key;
            }catch{warn()}
        }
    }
    function save(){
        if(!enabled || !page)return;
        dirty=true;
        return saving ||= flush().finally(()=>{saving=null});
    }
    return {
        async open(browser,options){
            if(enabled){
                try{
                    const {state}=await call('load');
                    if(state)return await browser.newContext({...options,storageState:state});
                    if(state!==null)throw Error();
                }catch{enabled=false;warn()}
            }
            return browser.newContext(options);
        },
        start(target){
            if(!enabled)return;
            page=target;
            save();
            timer=setInterval(save,15000);
            timer.unref();
        },
        privateMode(value){privateMode=value},
        save,
        finish(){clearInterval(timer);return save()}
    };
};
