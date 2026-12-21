const $ = id => document.getElementById(id);
const compact = matchMedia('(max-width: 800px)');
const names = {
  'scenarios/drip_irrigation.yaml': 'Drip-irrigated',
  'demo.yaml': 'Demo field',
  'scenarios/rain_shower.yaml': 'Rain shower',
  'scenarios/hot_afternoon.yaml': 'Hot afternoon',
  'scenarios/censored_hard_soil.yaml': 'Hard soil',
  'scenarios/cookfarm_fit.yaml': 'Cook Farm soil',
  'scenarios/monsoon_shower.yaml': 'Monsoon shower',
  'scenarios/rover_v2.yaml': 'Rover v2',
  'scenarios/rover_v3.yaml': 'Rover v3',
};
const hints = {
  planned_survey: 'Cover the field first, then refine the map near dry areas.',
  spatial_coverage: 'Spread stops evenly across the field to lower map uncertainty.',
  moisture_seeker: 'Follow low readings to look for dry soil.',
};
const policyName = key => [...$('policy').options].find(o => o.value === key)?.text ?? key.replaceAll('_', ' ');
const hint = () => $('policyHint').textContent = hints[$('policy').value];
$('policy').onchange = hint;
hint();
const toggleSetup = () => { $('settings').open = !compact.matches; };
compact.addEventListener('change', toggleSetup);
toggleSetup();

async function api(url, options) {
  const response = await fetch(url, options);
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'HTTP ' + response.status);
  return data;
}
function error(message) {
  $('error').hidden = false;
  $('error').textContent = message;
}
function rows(id, entries) {
  $(id).replaceChildren();
  for (const [key, value] of entries) {
    const term = document.createElement('dt');
    const result = document.createElement('dd');
    term.textContent = key;
    result.textContent = value;
    $(id).append(term, result);
  }
}
function showRules({rules}) {
  rows('rules', [
    ['Max. map error', rules.max_rmse.toFixed(4) + ' m³/m³'],
    ['Dry area found', '≥ ' + Math.round(rules.min_dry_recall * 100) + '%'],
    ['Dry-zone F1', '≥ ' + rules.min_dry_f1.toFixed(2)],
    ['Valid readings', '≥ ' + Math.round(rules.min_probe_success * 100) + '%'],
    ['Max. plant contacts', rules.max_plant_contacts],
  ]);
  $('limits').hidden = false;
}
function display(run, autoplay = false) {
  const id = run && encodeURIComponent(run.id);
  const replay = $('replay');
  replay.hidden = !!run && !run.scene;
  $('empty').hidden = !replay.hidden;
  if (replay.hidden) {
    replay.removeAttribute('src');
    $('empty').textContent = 'This survey has no 3D recording. Open the Console for results or start a new survey.';
  } else {
    const params = new URLSearchParams({scene: run ? '/api/run/scene.json?id=' + id : '/api/example/scene.json'});
    if (!autoplay) params.set('paused', '');
    if (!run) params.set('example', '');
    else if (!autoplay) params.set('completed', '');
    replay.src = '/viewer/index.html?' + params;
  }
  $('current').hidden = false;
  $('source').textContent = run ? 'Survey result' : 'Example survey';
  const info = [
    ['Field', run ? names[run.field] || run.field || 'Custom field' : 'Demo field'],
    ['Strategy', policyName(run?.policy ?? 'planned_survey')],
    ['Seed', run?.seed ?? (run ? 'Unknown' : 7)],
  ];
  if (run) {
    info.push(['Verdict', {SUCCESS:'Success', PARTIAL:'Partial', FAIL:'Failed'}[run.verdict] ?? run.verdict]);
    if (run.valve_schedule) {
      info.push(['Irrigation', `${run.valve_schedule.zones_to_irrigate}/${run.valve_schedule.zone_count} zones · ${run.valve_schedule.total_litres} L`]);
    }
    $('csv').href = '/api/run/readings.csv?id=' + id;
    $('open').href = '/console#' + id;
  }
  rows('summary', info);
  const reason = run?.why;
  const formatted = reason ? reason.split('; ').filter(Boolean).map(line => line[0].toUpperCase() + line.slice(1)).join('. ') : '';
  $('note').textContent = run
    ? (formatted ? formatted + '.' : 'All survey targets met.')
    : 'Explore the replay, or start a survey with the settings above.';
  $('debrief').hidden = !run?.debrief;
  $('dtext').textContent = run?.debrief?.split('(AI-generated)').pop().split('\n---')[0].replaceAll('**', '').trim() ?? '';
  $('actions').hidden = !run;
  $('statusText').textContent = run ? 'Saved survey  /  Seed ' + run.seed : 'Example  /  Seed 7';
}
for (const b of document.querySelectorAll('[data-d]')) {
  b.onclick = () => { $('stops').value = Math.max(10, Math.min(100, Number($('stops').value) + Number(b.dataset.d))); };
}

let started = false;
$('survey').onsubmit = async event => {
  event.preventDefault();
  if ($('go').disabled) return;
  started = true;
  const request = {
    field: $('field').value, policy: $('policy').value,
    stops: $('stops').valueAsNumber, seed: $('seed').value === '' ? null : $('seed').valueAsNumber,
  };
  $('inputs').disabled = $('go').disabled = true;
  $('error').hidden = true;
  $('goText').textContent = 'Simulating…';
  $('statusText').textContent = 'Computing survey';
  $('job').hidden = false;
  $('job').textContent = 'Calculating the route and probe readings…';
  try {
    const {job} = await api('/api/runs', {method: 'POST', headers: {'Content-Type':'application/json'}, body: JSON.stringify(request)});
    let state;
    const deadline = Date.now() + 180000;
    do {
      if (Date.now() > deadline) throw new Error('Survey timed out.');
      await new Promise(resolve => setTimeout(resolve, 500));
      state = await api('/api/jobs/' + encodeURIComponent(job));
      $('job').textContent = state.state === 'queued' ? 'Waiting for the current survey to finish…' : 'Building the moisture maps for seed ' + state.seed + '…';
    } while (['running','queued'].includes(state.state));
    if (state.state === 'error') throw new Error(state.error);
    display(await api('/api/run?id=' + encodeURIComponent(state.run)), true);
    if (compact.matches) $('settings').open = false;
  } catch (e) {
    error('Could not load the new survey. ' + e.message);
    $('statusText').textContent = 'Survey unavailable';
  } finally {
    $('goText').textContent = 'Start survey';
    $('job').hidden = true;
    $('inputs').disabled = $('go').disabled = false;
  }
};
const tour = {key:'smc-tour-simulator',steps:[
  {target:'#field', enter: () => { $('settings').open = true; }, title:'Choose a field',text:'Try the demo field for steady conditions. Choose rain, heat or irrigation to see how water moves during a survey.'},
  {target:'#policy',title:'Pick a sampling strategy',text:'The strategy decides where to probe. Keep the same seed and number of stops to compare two strategies on the same field.'},
  {target:'#go',title:'Start a survey',text:'Each stop is a probe attempt. When the calculation finishes, the replay starts and the Console saves your results.'},
  {target:'.stage',enter:toggleSetup,title:'Inspect the replay',text:'Use the timeline to jump between stops. Drag to orbit and scroll to zoom. Choose a ground layer to compare the rover’s estimate with the simulated soil.'},
  {target:'.pages',title:'Review your data',text:'Select a point on the field map to inspect its reading. Open Console to compare surveys, download readings or repeat a run.'},
]};
$('tourBtn').onclick = () => Tour.start(tour);
async function init() {
  for (const [key, label] of Object.entries(names)) $('field').add(new Option(label, key));
  api('/api/rules').then(showRules).catch(e => error('Targets unavailable. ' + e.message));
  try {
    const {runs, fields, busy} = await api('/api/runs');
    for (const option of [...$('field').options]) if (!fields.includes(option.value)) option.remove();
    for (const key of fields) {
      if (![...$('field').options].some(o => o.value === key)) {
        $('field').add(new Option(names[key] || key.replace(/^scenarios\/|\.yaml$/g, '').replaceAll('_', ' '), key));
      }
    }
    $('go').disabled = false;
    const latest = runs.length && await api('/api/run?id=' + encodeURIComponent(runs[0].id));
    if (!started) {
      display(latest || null);
      if (busy) $('statusText').textContent = 'Another survey is running';
    }
  } catch (e) {
    if (!started) {
      $('go').disabled = false;
      $('empty').textContent = 'Could not open the survey. Reload the page to retry.';
      error('Cannot load surveys. ' + e.message);
    }
  }
  Tour.firstVisit(tour);
}
init();
