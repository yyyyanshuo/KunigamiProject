// Run with: node --test tests/test_voice_call_silence.cjs
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const test = require('node:test');
const assert = require('node:assert/strict');
const {TurnDetector, hasSpeech, wavBlob} = require(path.resolve('static/call-speech.js'));

const pipelineSource = fs.readFileSync(path.resolve('static/call-speech.js'), 'utf8');
const loud = () => new Int16Array(1600).fill(6000);
const quiet = () => new Int16Array(1600);

function harness(options = {}) {
  const timers = new Map(), sockets = [], turns = [], errors = [], statuses = [];
  let now = 0, nextTimer = 0, batches = 0, vadProbability;
  class FakeVAD {
    constructor(callbacks) { this.callbacks=callbacks;this.closed=false;this.pending=new Map();Promise.resolve().then(()=>callbacks.onReady()); }
    reset() { this.pending.clear(); }
    push(pcm,at) { this.callbacks.onFrames([{probability:vadProbability??(pcm[0]===6000?.98:.01),at,duration:100}],at); }
    close() { this.closed=true; }
  }
  class Socket {
    constructor(url) { this.url = new URL(url); this.readyState = 0; this.bufferedAmount = 0; this.sent = []; sockets.push(this); }
    send(text) { this.sent.push(JSON.parse(text)); }
    close() { this.readyState = 3; }
    message(message) { this.onmessage?.({data:JSON.stringify(message)}); }
    ready() { this.readyState = 1; this.message({message_type:'session_started'}); }
  }
  const timer = (fn, ms, repeat = false) => { const id=++nextTimer; timers.set(id,{fn,ms,repeat,at:now+ms}); return id; };
  const sandbox = {
    module:{exports:{}}, console, URL, Blob, AbortController, DOMException, Int16Array, Uint8Array, ArrayBuffer, DataView,
    performance:{now:()=>now}, Date, Math, WebSocket:Socket, SakiCallVAD:{CallVoiceDetector:FakeVAD},
    btoa:text=>Buffer.from(text,'binary').toString('base64'),
    setTimeout:(fn,ms)=>timer(fn,ms), clearTimeout:id=>timers.delete(id),
    setInterval:(fn,ms)=>timer(fn,ms,true), clearInterval:id=>timers.delete(id),
    ...options.globals,
  };
  vm.runInNewContext(pipelineSource, sandbox);
  const input = new sandbox.module.exports.CallSpeechInput({
    workletUrl:'/static/call-audio-worklet.js',
    fetchToken:async()=>({token:'test-only'}),
    transcribe:async(blob,signal)=>{batches++; return options.transcribe ? options.transcribe(blob,signal) : {text:'补救识别',hasSpeech:true};},
    onTurn:turn=>turns.push(turn), onError:(error,retry)=>errors.push({error,retry}), onStatus:status=>statuses.push(status),
    ...options.pipeline,
  });
  const flush = async()=>{for(let i=0;i<15;i++)await Promise.resolve();};
  return {
    input,sockets,turns,errors,statuses,timers,sandbox,flush,
    get batches(){return batches;},
    async start() { input.stream={getTracks:()=>[]}; input.startVAD(); await flush(); input.resume(); await flush(); sockets.at(-1)?.ready(); },
    async advance(ms) {
      const end=now+ms;
      for (;;) {
        const due=[...timers].filter(([,t])=>t.at<=end).sort((a,b)=>a[1].at-b[1].at)[0];
        if (!due) break;
        const [id,t]=due;now=t.at;
        if(t.repeat)t.at+=t.ms;else timers.delete(id);
        t.fn();await flush();
      }
      now=end;await flush();
    },
    async frame(pcm=loud(),probability) { vadProbability=probability;await this.advance(100); input.audio(pcm); await flush(); },
    async speak() { await this.frame();await this.frame(); },
  };
}

async function silence(h, ms=3000) { for(let i=0;i<ms/100;i++) await h.frame(quiet()); }

test('committed preview never sends; all turns wait 3s then re-recognize full recording',async()=>{
  const transcript='等一下。（敲门声）我去看看。';
  const h=harness({transcribe:async()=>({text:transcript,hasSpeech:true}),pipeline:{fetchToken:async()=>({token:'test-only',keyterms:['凛君','凛くん']})}});await h.start();
  assert.deepEqual(h.sockets[0].url.searchParams.getAll('keyterms'), ['凛君','凛くん']);
  assert.equal(h.sockets[0].url.searchParams.get('vad_silence_threshold_secs'),'1.5');
  await h.speak();await h.speak();
  h.sockets[0].message({message_type:'committed_transcript',text:'错误的实时文字'});
  await silence(h,2900);assert.equal(h.turns.length,0);assert.equal(h.batches,0);
  await silence(h,100);assert.equal(h.batches,1);assert.equal(h.turns[0].text,transcript);
  assert.equal(h.turns[0].metrics.source,'batch_recording');
  await h.advance(4000);assert.equal(h.turns.length,1);
});

test('idle buffers bounded; recording limit requires manual send instead of splitting speech',async()=>{
  const t=new TurnDetector();for(let i=0;i<36000;i++)t.audio(quiet(),i*100);
  assert.equal(t.endpoint(3600000),null);assert.equal(t.frames.length,0);assert.equal(t.preRoll.length,100);
  const h=harness({pipeline:{maxTurnMs:1000},transcribe:async()=>({text:'（敲门声）',hasSpeech:false})});await h.start();
  for(let i=0;i<20;i++)await h.speak();
  assert.equal(h.batches,0);assert(h.input.recordingFull);assert(h.statuses.includes('limit'));
  assert.equal(h.input.turn.frames.length,10);
  await h.input.commitNow();assert.deepEqual(h.turns.map(turn=>turn.text),['（敲门声）']);
});

test('sound-only batch result is delivered once after normal endpointing',async()=>{
  const h=harness({transcribe:async()=>({text:'[noise]',hasSpeech:false})});
  await h.start();h.sockets[0].message({message_type:'partial_transcript',text:'[noise]'});
  await silence(h,4000);assert.equal(h.batches,0);
  await h.speak();await silence(h);await silence(h,1000);
  assert.equal(h.batches,1);assert.deepEqual(h.turns.map(turn=>turn.text),['[noise]']);
});

test('empty ASR retains audio for retry/continuation and does not loop or use preview',async()=>{
  const h=harness({transcribe:async()=>({text:'[silence]（静音）',hasSpeech:false})});
  await h.start();await h.speak();h.sockets[0].message({message_type:'committed_transcript',text:'不可靠字幕'});
  await silence(h);const size=h.input.pending.blob.size;await silence(h,1000);
  assert.equal(h.batches,1);assert.equal(h.turns.length,0);assert(h.statuses.includes('empty'));
  assert(h.input.turn.frames.length);h.input.options.transcribe=async blob=>{
    assert(blob.size>size);return{text:'继续说后的完整录音',hasSpeech:true};
  };
  await h.speak();await silence(h);assert.equal(h.turns[0].text,'继续说后的完整录音');
});
