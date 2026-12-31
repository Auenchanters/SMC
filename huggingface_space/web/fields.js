// Both pages must use the same field labels for display and search.
const SMC_FIELDS = Object.freeze({
  'scenarios/drip_irrigation.yaml': 'Drip-irrigated',
  'demo.yaml': 'Demo field',
  'scenarios/india_kolar_tomato_v3.yaml': 'Kolar tomato (simulated)',
  'scenarios/india_nashik_grapes_v3.yaml': 'Nashik grapes (simulated)',
  'scenarios/india_solapur_pomegranate_v3.yaml': 'Solapur pomegranate (simulated)',
  'scenarios/india_jalgaon_banana_v3.yaml': 'Jalgaon banana (simulated)',
  'scenarios/india_maharashtra_sugarcane_early_v3.yaml': 'Early sugarcane (simulated)',
  'scenarios/rain_shower.yaml': 'Rain shower',
  'scenarios/hot_afternoon.yaml': 'Hot afternoon',
  'scenarios/censored_hard_soil.yaml': 'Hard soil',
  'scenarios/cookfarm_fit.yaml': 'Cook Farm soil',
  'scenarios/monsoon_shower.yaml': 'Monsoon shower',
  'scenarios/rover_v2.yaml': 'Rover v2',
  'scenarios/rover_v3.yaml': 'Rover v3',
  'scenarios/rover_v5.yaml': 'Rover v5',
});

// Poll quickly for a repeat, then back off during longer surveys.
async function waitForSurvey(job, onProgress) {
  const deadline = Date.now() + 180000;
  let delay = 60;
  while (Date.now() < deadline) {
    await new Promise(resolve => setTimeout(resolve, delay));
    const state = await api('/api/jobs/' + encodeURIComponent(job));
    if (state.state === 'error') throw new Error(state.error);
    if (state.state === 'done') return state;
    onProgress?.(state);
    delay = Math.min(500, Math.round(delay * 1.35));
  }
  throw new Error('Survey timed out.');
}
