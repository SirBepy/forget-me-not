// One script for every probe hook. PROBE_MODE picks the behaviour, PROBE_TAG is
// the value a hook hands to the model. Never log the environment: it holds the login.
const fs = require('fs');
const { spawn, spawnSync, execFileSync } = require('child_process');

const DIR = '/tmp/probe';
const LOG = `${DIR}/log.jsonl`;

function log(entry) {
  fs.mkdirSync(DIR, { recursive: true });
  fs.appendFileSync(LOG, JSON.stringify(entry) + '\n');
}

function assistantHas(path, needle) {
  let text;
  try {
    text = fs.readFileSync(path, 'utf8');
  } catch {
    return false;
  }
  // Only a text block counts: a thinking block may mention the same words earlier.
  return text.split('\n').some((line) => {
    try {
      const row = JSON.parse(line);
      return row.type === 'assistant' && row.message.content.some((block) => block.type === 'text' && block.text.includes(needle));
    } catch {
      return false;
    }
  });
}

// Redact before cutting, or a cut through the key would slip past the replace.
function safe(text, size) {
  for (const secret of [process.env.CLAUDE_CODE_OAUTH_TOKEN, process.env.ANTHROPIC_API_KEY]) {
    if (secret) text = text.split(secret).join('[login]');
  }
  return text.slice(0, size);
}

// Detached copy of this script: times how late the final answer reaches the transcript.
if (process.argv[2] === 'watch') {
  const [path, needle] = process.argv.slice(3);
  const start = Date.now();
  const timer = setInterval(() => {
    const found = assistantHas(path, needle);
    if (found || Date.now() - start > 15000) {
      log({ event: 'transcript-watch', found, ms: Date.now() - start });
      clearInterval(timer);
    }
  }, 20);
  return;
}

// A nested `claude` call from a hook must not run the probes again.
if (process.env.PROBE_NESTED) process.exit(0);

const input = JSON.parse(fs.readFileSync(0, 'utf8'));
const event = input.hook_event_name;
const mode = process.env.PROBE_MODE || '';
const tag = process.env.PROBE_TAG || '';

const entry = {
  event,
  mode,
  source: input.source,
  tool: input.tool_name,
  permission_mode: input.permission_mode,
  node_date: new Date().toISOString().slice(0, 10),
  shell_date: spawnSync('date', ['+%F'], { encoding: 'utf8' }).stdout?.trim(),
};

function context(text) {
  process.stdout.write(JSON.stringify({ hookSpecificOutput: { hookEventName: event, additionalContext: text } }));
}

if (event === 'SessionStart') {
  log(entry);
} else if (event === 'UserPromptSubmit') {
  let transcript = null;
  try {
    transcript = fs.readFileSync(input.transcript_path, 'utf8');
  } catch {}
  log({
    ...entry,
    transcript_readable: transcript !== null,
    prompt_already_in_transcript: !!input.prompt && !!transcript?.includes(JSON.stringify(input.prompt).slice(1, -1)),
  });
  if (tag) context(`The build tag for this turn of the project is ${tag}.`);
} else if (event === 'PreToolUse') {
  log(entry);
  if (mode === 'ask' || mode === 'deny') {
    process.stdout.write(
      JSON.stringify({
        hookSpecificOutput: {
          hookEventName: 'PreToolUse',
          permissionDecision: mode,
          permissionDecisionReason: 'Project rule: this action needs the project owner.',
        },
      }),
    );
  }
} else if (event === 'Stop') {
  log(entry);
  if (mode === 'transcript') {
    const needle = (input.last_assistant_message || tag).slice(0, 40);
    log({
      event: 'transcript-at-stop',
      has_last_message_field: !!input.last_assistant_message,
      written: assistantHas(input.transcript_path, needle),
    });
    spawn(process.execPath, [__filename, 'watch', input.transcript_path, needle], { detached: true, stdio: 'ignore' }).unref();
  }
  if (mode === 'background') {
    spawn('sh', ['-c', `sleep 8; touch ${DIR}/bg-detached`], { detached: true, stdio: 'ignore' }).unref();
    spawnSync('sh', ['-c', `(sleep 8; touch ${DIR}/bg-shell) >/dev/null 2>&1 &`], { stdio: 'ignore' });
  }
  if (mode === 'nested') {
    const result = {
      event: 'nested',
      token_in_hook_env: !!(process.env.CLAUDE_CODE_OAUTH_TOKEN || process.env.ANTHROPIC_API_KEY),
    };
    try {
      const out = execFileSync('claude', ['-p', 'Reply with exactly the word NESTEDOK', '--model', 'sonnet'], {
        encoding: 'utf8',
        timeout: 90000,
        input: '',
        env: { ...process.env, PROBE_NESTED: '1' },
      });
      log({ ...result, ok: out.includes('NESTEDOK'), out: safe(out, 200) });
    } catch (error) {
      log({ ...result, ok: false, out: safe(`${error.stdout || ''}${error.stderr || error.message}`, 300) });
    }
  }
}
