/* ZoeVoiceGen Studio stays inside the main ZoeOS shell. */
(() => {
  'use strict';
  if (document.getElementById('voiceStudioPanel')) return;
  const button = document.createElement('button');
  button.id = 'voiceStudioButton'; button.type = 'button';
  button.textContent = 'Voice Studio'; button.setAttribute('aria-expanded', 'false');
  (document.querySelector('.top-actions') || document.body).append(button);
  const panel = document.createElement('section');
  panel.id = 'voiceStudioPanel'; panel.hidden = true;
  panel.setAttribute('aria-label', 'ZoeVoiceGen voice profiles and training');
  panel.innerHTML = `
    <header class="vgs-header"><div><small>ZOEVOICEGEN / STUDIO M1</small><h2>Your voices. One workspace.</h2><p>Profiles, recordings and training inside ZoeOS.</p></div><button type="button" id="vgsClose" aria-label="Close Voice Studio">Close</button></header>
    <p class="vgs-notice">The current local training preset is <strong>engineering VC</strong>: MFCC + pYIN + Griffin-Lim. Production voice quality and native TTS training are not enabled here.</p>
    <div id="vgsStatus" role="status" aria-live="polite">Reading voice profiles…</div>
    <div class="vgs-grid">
      <section class="vgs-card"><h3>01 / Voice profile</h3><label for="vgsProfile">Profile</label><select id="vgsProfile"></select><p id="vgsProfileState"></p><button type="button" id="vgsUse">Use in ChatBox conversion</button><button type="button" id="vgsDefault">Use system default instead</button><p class="vgs-fine">Selected-profile conversion cleans an already-isolated vocal. Remove music and competing voices with ZoeIsolate first; this engineering path does not download separation models.</p>
        <hr><label for="vgsName">New voice name</label><input id="vgsName" maxlength="80" placeholder="Name your voice">
        <label class="vgs-check"><input type="checkbox" id="vgsAuthorised">This is my voice, or I have the speaker’s permission to create and use this profile.</label>
        <button type="button" id="vgsCreate">Create profile</button>
        <div class="vgs-actions"><a id="vgsExport">Export profile (.zvoice)</a><button type="button" id="vgsImport">Import profile</button><input hidden type="file" id="vgsPackage" accept=".zvoice"></div>
        <p class="vgs-fine">Trained profiles export data-only model weights. Recordings and optimiser state stay private. Legacy pickle-based model packages are refused.</p>
      </section>
      <section class="vgs-card"><h3>02 / Recordings</h3><p>Use separate recordings of one authorised voice. Noise cleanup is built in; remove music and competing voices before adding clips here.</p>
        <label class="vgs-upload" for="vgsFiles">Add recordings<input id="vgsFiles" type="file" multiple accept="audio/*,.wav,.mp3,.m4a,.aac,.flac,.ogg"></label>
        <p id="vgsDataset" class="vgs-fine">Up to 64 MB per recording; 1 GB per profile.</p><div id="vgsSamples"></div>
      </section>
      <section class="vgs-card"><h3>03 / Train and compare</h3><p>One original recording is held out for validation. Training runs on the ZoeOS host, not on your phone.</p>
        <div class="vgs-fields"><label>Total epochs<input id="vgsEpochs" type="number" value="20" min="1" max="200"></label><label>Batch size<input id="vgsBatch" type="number" value="2" min="1" max="4"></label></div>
        <label class="vgs-check"><input type="checkbox" id="vgsClean">The recordings contain only the intended, isolated voice.</label>
        <label class="vgs-check"><input type="checkbox" id="vgsConfirm">I approve a local engineering training job on this host.</label>
        <div class="vgs-actions"><button type="button" id="vgsCheck">Check readiness</button><button type="button" id="vgsTrain">Start training</button></div>
        <p class="vgs-fine">No cloud GPU is provisioned and no model download is started. A checkpoint is not a production-quality voice until it has been properly evaluated and listened to.</p>
        <div id="vgsJobs"></div>
      </section>
    </div>`;
  document.body.append(panel);
  const $ = id => document.getElementById(id);
  let state = {profiles: [], jobs: []}, token = '', profileId = '', busy = false, timer;
  let samplesSignature = '', jobsSignature = '', profilesSignature = ''; 
  const message = (text, failed = false) => { $('vgsStatus').textContent = text; $('vgsStatus').dataset.failed = String(failed); };
  function element(tag, text, className) { const node = document.createElement(tag); if (text) node.textContent = text; if (className) node.className = className; return node; }
  async function call(path, body) {
    const response = await fetch('/api/voice/studio/' + path, body === undefined ? {credentials: 'same-origin'} : {
      method: 'POST', credentials: 'same-origin', headers: {'Content-Type': 'application/json', 'X-Zoe-Studio-Token': token}, body: JSON.stringify(body),
    });
    const data = await response.json();
    if (!response.ok || data.ok === false) throw new Error(data.error || 'Voice Studio request failed');
    return data;
  }
  const currentProfile = () => state.profiles.find(p => p.id === profileId);
  const trainingArgs = () => ({profile_id: profileId, epochs: Number($('vgsEpochs').value), batch_size: Number($('vgsBatch').value),
    confirmed: $('vgsConfirm').checked, clean_voice_confirmed: $('vgsClean').checked});
  async function action(fn) { if (busy) return; busy = true; try { await fn(); await refresh(); } catch (error) { message(error.message, true); } finally { busy = false; } }
  function render() {
    const select = $('vgsProfile');
    const pSig = JSON.stringify(state.profiles.map(p => [p.id,p.name]));
    if (profilesSignature !== pSig) {
      profilesSignature = pSig; select.replaceChildren();
      for (const p of state.profiles) { const option = element('option', p.name); option.value = p.id; select.append(option); }
    }
    if (!state.profiles.some(p => p.id === profileId)) profileId = state.active_profile_id || state.profiles[0]?.id || '';
    select.value = profileId;
    const p = currentProfile();
    for (const id of ['vgsUse','vgsFiles','vgsCheck','vgsTrain']) $(id).disabled = !p;
    $('vgsExport').hidden = !p;
    if (p) $('vgsExport').href = '/api/voice/studio/profiles/export?profile_id=' + encodeURIComponent(p.id);
    $('vgsProfileState').textContent = p ? `${p.state.replaceAll('_',' ')}${state.active_profile_id === p.id ? ' · selected for ChatBox' : ''}` : 'Create your first voice profile.';
    $('vgsDataset').textContent = p ? `${p.samples.length} recordings · ${p.samples.reduce((n,s) => n + s.seconds, 0).toFixed(1)} seconds · 64 MB per file` : 'Up to 64 MB per recording; 1 GB per profile.';
    const sig = JSON.stringify([p?.id, p?.samples]);
    if (samplesSignature !== sig) {
      samplesSignature = sig; $('vgsSamples').replaceChildren();
      for (const sample of p?.samples || []) {
        const row = element('div', '', 'vgs-sample'); row.append(element('strong', sample.filename), element('small', `${sample.seconds}s · ${sample.sample_rate} Hz`));
        const audio = document.createElement('audio'); audio.controls = true; audio.preload = 'none'; audio.src = `/api/voice/studio/sample?profile_id=${p.id}&sample_id=${sample.id}`;
        const remove = element('button', 'Remove'); remove.type = 'button'; remove.addEventListener('click', () => action(() => call('samples/remove', {profile_id: p.id, sample_id: sample.id})));
        row.append(audio, remove); $('vgsSamples').append(row);
      }
    }
    const jobs = state.jobs.filter(j => j.profile_id === p?.id).slice(-8).reverse();
    const jSig = JSON.stringify([jobs, p?.selected_checkpoint]);
    if (jobsSignature !== jSig) {
      jobsSignature = jSig; $('vgsJobs').replaceChildren();
      for (const job of jobs) {
        const row = element('div', '', 'vgs-job'); row.append(element('strong', `${job.state} · ${job.epoch}/${job.total_epochs} epochs`));
        const progress = document.createElement('progress'); progress.max = job.total_epochs; progress.value = job.epoch; progress.setAttribute('aria-label', 'Training epochs'); row.append(progress);
        if (job.error) row.append(element('p', job.error));
        if (['queued','preparing','extracting','training','validating'].includes(job.state)) {
          const cancel = element('button', 'Cancel job'); cancel.type = 'button'; cancel.addEventListener('click', () => action(() => call('training/cancel', {job_id: job.id}))); row.append(cancel);
        } else if (job.checkpoint_sha256) {
          const resume = element('button', 'Resume to total epochs above'); resume.type = 'button'; resume.addEventListener('click', () => action(() => call('training/start', {...trainingArgs(), resume_job_id: job.id}))); row.append(resume);
        }
        if (job.state === 'completed') {
          row.append(element('small', `Held-out mel loss: ${Number(job.result.validation_mel_l1).toFixed(4)} · engineering, not human-reviewed`));
          const audio = document.createElement('audio'); audio.controls = true; audio.preload = 'none'; audio.src = '/api/voice/studio/preview?job_id=' + job.id; row.append(audio);
          const use = element('button', p.selected_checkpoint === job.id ? 'Selected checkpoint' : 'Use this checkpoint'); use.type = 'button'; use.disabled = p.selected_checkpoint === job.id;
          use.addEventListener('click', () => action(() => call('checkpoints/select', {profile_id: p.id, checkpoint_id: job.id}))); row.append(use);
        }
        $('vgsJobs').append(row);
      }
    }
  }
  async function refresh() { state = await call('state'); token = state.token; render(); if (state.selection_error) message('Saved voice selection is damaged. Clear the selection or select a valid profile to recover.', true); else if ($('vgsStatus').textContent === 'Reading voice profiles…') message('Create or select a voice profile to begin.'); }
  async function poll() {
    clearTimeout(timer);
    if (panel.hidden) return;
    try { await refresh(); } catch (error) { message(error.message, true); }
    timer = setTimeout(poll, 1800);
  }
  function open() { panel.hidden = false; document.body.classList.add('voice-studio-open'); button.setAttribute('aria-expanded','true'); if (window.ZoePresence) window.ZoePresence.apply('tools'); else document.getElementById('zoeStage')?.classList.add('presence-overlay'); poll(); $('vgsClose').focus(); }
  function close() { panel.hidden = true; document.body.classList.remove('voice-studio-open'); button.setAttribute('aria-expanded','false'); clearTimeout(timer); window.ZoePresence?.apply(document.querySelector('.nav-item.active')?.dataset.view || 'home'); button.focus(); }
  button.addEventListener('click', open); $('vgsClose').addEventListener('click', close);
  panel.addEventListener('keydown', e => { if (e.key === 'Escape') close(); });
  $('vgsProfile').addEventListener('change', e => { if (busy) { e.target.value = profileId; return; } profileId = e.target.value; render(); });
  $('vgsCreate').addEventListener('click', () => action(async () => { const data = await call('profiles/create', {name: $('vgsName').value, authorised: $('vgsAuthorised').checked}); profileId = data.profile.id; $('vgsName').value = ''; message('Voice profile created. Add at least two separate recordings.'); }));
  $('vgsUse').addEventListener('click', () => action(async () => { await call('profiles/select', {profile_id: profileId}); message('Selected for ChatBox conversion. A trained checkpoint is required before conversion can run.'); }));
  $('vgsDefault').addEventListener('click', () => action(async () => { await call('profiles/clear', {}); message('System default voice backend restored.'); }));
  $('vgsCheck').addEventListener('click', () => action(async () => { const data = await call('training/preflight', trainingArgs()); message((data.ready ? 'Ready for local engineering training. ' : 'Blocked: ' + data.blockers.join(', ') + '. ') + data.warnings.join(' '), !data.ready); }));
  $('vgsTrain').addEventListener('click', () => action(async () => { await call('training/start', trainingArgs()); message('Local training job queued. Progress below comes from the actual worker.'); }));
  function b64(bytes) { let s=''; for (let i=0;i<bytes.length;i+=32768) s += String.fromCharCode(...bytes.subarray(i,i+32768)); return btoa(s); }
  async function upload(file, packageMode = false) {
    const id = profileId;
    const started = await call('uploads/begin', {profile_id: id, filename: file.name, size: file.size, package: packageMode, authorised: $('vgsAuthorised').checked});
    try {
      let index = 0;
      for (let offset=0; offset<file.size; offset+=started.chunk_bytes) {
        const bytes = new Uint8Array(await file.slice(offset,offset+started.chunk_bytes).arrayBuffer());
        const data = await call('uploads/chunk', {upload_id: started.upload_id, index: index++, data: b64(bytes)});
        message(`Uploading ${file.name}: ${Math.round(data.received/data.total*100)}%`);
      }
      const result = await call('uploads/commit', {upload_id: started.upload_id});
      if (result.profile) profileId = result.profile.id;
      message(result.notice || (result.duplicate ? 'Duplicate recording skipped.' : 'Recording added and its audio stream checked.'));
    } finally { await call('uploads/cancel', {upload_id: started.upload_id}).catch(() => {}); }
  }
  $('vgsFiles').addEventListener('change', () => { const files = [...$('vgsFiles').files]; $('vgsFiles').value = ''; action(async () => { for (const file of files) await upload(file); }); });
  $('vgsImport').addEventListener('click', () => $('vgsPackage').click());
  $('vgsPackage').addEventListener('change', () => { const file = $('vgsPackage').files[0]; $('vgsPackage').value = ''; if (file) action(() => upload(file, true)); });
  window.ZoeVoiceStudio = Object.freeze({open, close, activeProfileId: () => state.active_profile_id});
})();
