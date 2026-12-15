'use strict';
// One short-lived local socket per browser job. Frames and user input never touch disk.
const net = require('node:net');
const path = require('node:path');
const {randomUUID,createHash} = require('node:crypto');

function sharedBrowser(page, publish, capture, inspectPage, checkpoint=()=>{}, privateMode=()=>{}) {
    const privacy=require('./private_takeover').privateTakeover(page,inspectPage);
    let revision = 0, status = 'active', question = '', progress = 'loading';
    let busy = false, server, lastFrame = '', frameUrl = '', lastTime = 0;
    let lastDigest='',navigation=0,issuedAt=0;
    page.on?.('framenavigated',frame=>{
        if(frame===page.mainFrame()){
            navigation++;
            lastFrame=frameUrl='';
        }
    });
    let answer = '', handedBack = false, pending = false;
    const report = () => publish({revision, status, question, progress});
    function transition(next, message = '') {
        status = next;
        question = message;
        revision++;
        lastFrame = '';
        report();
    }
    async function request(data) {
        if (data.revision !== revision || busy) return {error:data.action==='frame'?'retry':'stale'};
        const action = data.action;
        if (action === 'take' && status !== 'manual') {
            progress='private';
            // A pending model reply belongs to the pre-takeover page.
            privacy.begin();
            privateMode(true);
            handedBack = false;
            answer = '';
            transition('manual');
        } else if(status==='manual' && action==='review'){
            return privacy.preview();
        } else if(status==='manual' && action==='resume'){
            busy=true;
            try{
                handedBack=await privacy.finish(data);
                if(!handedBack)return {error:privacy.reason};
                privateMode(false);
                checkpoint();
                progress='reading';
                transition('active');
            }finally{busy=false}
        } else if (action === 'pause' && status === 'active') {
            transition('paused');
        } else if (action === 'resume' && (status==='paused' || (status==='waiting_for_user' && !question))) {
            if(status==='waiting_for_user')answer='Continue browsing. No permission for restricted actions was granted.';
            progress = 'reading';
            transition('active');
        } else if (action === 'answer' && status === 'waiting_for_user' && question && typeof data.accept === 'boolean') {
            answer = data.accept ? 'Approved once for the requested action only.' : 'Declined. Cancel the requested action.';
            progress = 'reading';
            transition('active');
        } else if (action === 'frame') {
            if (pending || Date.now()-lastTime < 300) return {error:'retry'};
            pending = true;
            lastTime = Date.now();
            const url = page.url(), documentId=navigation;
            try {
                let image;
                if(status==='manual'){
                    if(!/^https?:/.test(url))return {error:'unavailable'};
                    const bytes=await page.screenshot({type:'jpeg',quality:54,fullPage:false,scale:'css',timeout:3000});
                    if(bytes.length<=512000)image=bytes.toString('base64');
                }else if(await privacy.safe() && data.revision===revision){
                    image=await capture();
                    if(!await privacy.safe())image=null;
                }
                if (data.revision!==revision || documentId!==navigation)return {error:'retry'};
                if (!image || url !== page.url() || busy) {
                    lastFrame = '';
                    return {error:image?'retry':'unavailable'};
                }
                // An identical refresh in flight must not invalidate a tap on the displayed image.
                const digest=createHash('sha256').update(image).digest('hex');
                if(!lastFrame || url!==frameUrl || digest!==lastDigest || Date.now()-issuedAt>6000){
                    lastFrame=randomUUID();
                    issuedAt=lastTime;
                }
                lastDigest=digest;
                frameUrl=url;
                return {image,frame:lastFrame,revision,origin:status==='manual'?new URL(url).origin:undefined};
            } finally {pending = false}
        } else if (status === 'manual' && ['click','scroll','back','fill','field'].includes(action)) {
            // Focus is bound to a live element and URL, not to the most recent JPEG.
            if(action==='field'){
                if(frameUrl!==page.url())return {error:'stale'};
                busy=true;
                try{return await privacy.field()}finally{busy=false}
            }
            if (action!=='fill' && (!lastFrame || data.frame !== lastFrame || frameUrl !== page.url() ||
                Date.now()-issuedAt > 7000)) return {error:'stale'};
            lastFrame = '';
            revision++;
            report();
            busy = true;
            try {
                if (action === 'back') await page.goBack({waitUntil:'domcontentloaded',timeout:4500});
                if (action === 'click') {
                    if (![data.x,data.y].every(n=>Number.isFinite(n)&&n>=0&&n<=1)) return {error:'invalid'};
                    await privacy.click(Math.min(1279, data.x*1280),Math.min(799,data.y*800));
                }
                if (action === 'scroll') {
                    if (!Number.isInteger(data.dy) || Math.abs(data.dy)>1600) return {error:'invalid'};
                    await page.mouse.wheel(0,data.dy);
                }
                if (action === 'fill') {
                    const error=await privacy.fill(data);
                    if(error)return error;
                }
                if(action==='scroll'||action==='back')privacy.record(action);
            } finally {busy=false;checkpoint()}
        } else return {error:'invalid'};
        return {status,revision};
    }
    return {
        get revision(){return revision},
        get status(){return status},
        request,
        safe:privacy.safe,
        get maskFields(){return privacy.maskFields},
        protect(){progress=privacy.reason;transition('paused')},
        setProgress(value){progress=value; report()},
        isCurrent(id){return revision===id && status==='active'},
        wait(message){transition('waiting_for_user',message)},
        reply(value){answer=value; transition('active')},
        consumeAnswer(){const value=answer; answer=''; return value},
        consumeReturn(){const value=handedBack; handedBack=false; return value},
        async run(fn){
            busy=true;
            try{return await fn()}finally{busy=false;checkpoint()}
        },
        async listen(root,job){
            if (!job.id || !job.step_token) return;
            const socket=path.join(root,'.agent-runtime',job.id+'.sock');
            server=net.createServer(client=>{
                client.setTimeout(8500,()=>client.destroy());
                client.on('error',()=>client.destroy());
                client.setEncoding('utf8');
                let body='', done=false;
                client.on('data',async chunk=>{
                    if(done)return;
                    body+=chunk;
                    if(body.length>18000)return client.destroy();
                    if(!body.includes('\n'))return;
                    done=true;
                    try{
                        const data=JSON.parse(body);
                        if(data.token!==job.step_token)return client.destroy();
                        client.end(JSON.stringify(await request(data)));
                    }catch{client.end('{"error":"unavailable"}')}
                });
            });
            await new Promise((resolve,reject)=>{server.once('error',reject);server.listen(socket,resolve)});
        },
        close(){server?.close()}
    };
}

module.exports={sharedBrowser};
