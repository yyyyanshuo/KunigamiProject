const assert = require('node:assert/strict');
const path = require('node:path');
const {CallSpeechInput, TurnDetector} = require(path.resolve('static/call-speech.js'));

async function check(text, hasSpeech, expected) {
  const turns = [], errors = [], statuses = [];
  const input = new CallSpeechInput({
    transcribe: async () => ({text, hasSpeech}),
    onTurn: turn => turns.push(turn.text),
    onStatus: status => statuses.push(status),
    onError: error => errors.push(String(error)),
  });
  input.enabled = true;
  input.turn = new TurnDetector();
  input.turn.preRoll = [new Int16Array(16000)];
  await input.commitNow();
  assert.deepEqual(errors, []);
  assert.deepEqual(turns, expected);
  if (!expected.length) assert.ok(statuses.includes('empty'));
}
(async () => {
  const mixed = '等一下。（敲门声）我去看看。';
  await check(mixed, true, [mixed]);
  await check('（敲门声）', false, []);
  await check('[noise]', true, []);
  console.log('PASS mixed speech retains event; event alone produces no turn');
})().catch(error => {console.error(error);process.exitCode=1;});
