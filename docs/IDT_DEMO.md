# AgriRover IDT presentation and live demo

**Opening question** — We have time for 30 probes on a 40 m by 24 m tomato plot. Where should we check the drip lines first, and how much should we trust the answer?

This is a simulation of a Kolar-style plot. The agriculture and geometry assumptions still need a local field survey. The desktop app, presentation and recording use the same seed and configuration.

## Before entering the room

1. Take the folder `output/IDT-review`. It contains the PowerPoint with speaker notes, narrated MP4, matching SRT captions, and a static PDF. Keep a second copy on the presenting laptop. Test the projector, resolution, audio output and playback in Slide Show mode.
2. Choose one format for slide 6. **Recorded** — click the movie in desktop PowerPoint and play 2 minutes 38 seconds. **Live** — switch to the browser and follow the steps below. Return to slide 7 for the result. Leave the standalone MP4 ready in a local player. PDF export is static.
3. For a live run use the updated project checkout. The hosted Space may wake slowly and only had the earlier field list when checked. From the project root, start the following command in PowerShell. The first launch may require network access to prepare Gradio.

```powershell
.\scripts\idt_demo.ps1
```

Open [the local Simulator](http://127.0.0.1:7860/) in Chrome or Edge. After the first launch, `.\scripts\idt_demo.ps1 -Offline` uses the local dependency cache. Use `-Port 7876` and change the URL if port 7860 is busy. Leave the terminal open. Ctrl+C stops the server. Local rehearsal history is isolated in `output/idt/surveys`. This is a local demonstration, with no hardware connection.

## Run the live demonstration

| Movie cue | Operator action | What to explain |
|---|---|---|
| 0:00 | Open **Survey setup**. Choose **Kolar tomato (simulated)**. | A fixed sensor can tell us about one location. The question is which other rows deserve a check. |
| 0:22 | Choose **Planned survey**, set **30** stops and seed **7**. | Same starting field and budget make another route comparable. A seed fixes the random starting conditions. |
| 0:34 | Click **Start survey**. In Follow view, watch the first two stops. | The software computes a route, then replays it. Stop 1 reads 0.221 m³/m³. Stop 2 fails. The CSV leaves the value blank. |
| 0:56 | Select **Whole field**. Jump to the final stop using the end control. | The planner allocates 24 initial coverage targets, then uses the remaining budget to reduce uncertainty and dry-zone mistakes. |
| 1:09 | In ground layers select **Rover map**, then **Uncertainty**. | Dots are sampling locations. The area between them is estimated. A smooth surface can still hide narrow wet strips. |
| 1:33 | Select **Ground truth** and compare with the map. | Simulation gives us a hidden reference. A farm needs independent cores, including samples near the plants. |
| 1:46 | Open [Console](http://127.0.0.1:7860/console) and choose the latest Kolar planned run, seed 7. | Explain the **Partial** verdict using the table below. Five probes failed. Two map-quality checks missed their targets. |
| 2:10 | Download **Readings CSV** and **Irrigation CSV**. Show the first row. | The model flags all 15 rows. The export is a proposal for inspection. Never feed these assumed numbers to a pump. |
| 2:25 | Return to Simulator and change only the strategy to **Spatial coverage**. | The simple route wins on this particular plot. Compare the two Console entries or use the rehearsal figures. |

## The two runs to know

| Measure | Planned survey | Spatial coverage | Interpretation |
|---|---:|---:|---|
| Valid readings | 25/30 (83.3%) | 23/30 (76.7%) | Target ≥80% |
| Simulated plant contacts | 0 | 0 | Target 0 |
| Distance | 513.5 m | 366.6 m | Includes turning and travel |
| Simulated duration | 31 min 36 s | 26 min 17 s | The replay is accelerated |
| Dry recall | 51.4% | 66.3% | Proportion of actual dry area found |
| Dry precision | 47.5% | 45.1% | Proportion of predicted dry area that really was dry |
| Dry F1 | 0.493 | 0.537 | Project threshold ≥0.60 |
| Map RMSE | 0.0489 | 0.0444 | Project threshold ≤0.035 m³/m³ |
| Proposed volume | 12,222.5 L | 12,569.0 L | Model output only |

**What to say after the result** — On this seed, the shorter route detects more of the dry area. Planned survey gets two extra readings and slightly higher precision. Both miss our map targets. A route can change the finishing time and the moisture field evolves during the mission. Test both over many fields and an equal time limit before recommending one.

For a reproducible file-based backup to the live UI, run the following from the project root.

```powershell
$kolar = 'configs/scenarios/india_kolar_tomato_v3.yaml'
uv run --frozen agrisim run --config $kolar --policy planned_survey --budget 30 --seed 7 --scene --out output/idt/manual
uv run --frozen agrisim run --config $kolar --policy spatial_coverage --budget 30 --seed 7 --scene --out output/idt/manual
uv run --frozen agrisim walk --config $kolar --budget 30 --seed 7
```

If WebGL stalls, use the MP4. If the hall has no audio, narrate from the cue table or play the MP4 with the adjacent SRT enabled. If PowerPoint is unavailable, show pages 1–5 in the PDF, play the MP4 separately, then continue on page 7.

## Questions from a technical panel

**Is this AI?** The demo uses a planned route and geostatistics. The first pass uses k-means coverage, nearest-neighbour ordering and 2-opt route improvement. Later probes trade estimated map improvement and dry-zone decisions against travel and probing time. A learned PPO policy is a separate comparator. The optional language model explains already computed results.

**Does the rover see the hidden soil?** The simulator samples the hidden state through a noisy sensor. The ordinary planner gets observations, candidates, costs and timing. The benchmark also has a deliberately privileged oracle. We swapped unseen raster cells in a test and verified that the normal route and estimated map stayed unchanged.

**What do the numbers mean?** VWC is water volume divided by soil volume. A reading of 0.221 is 22.1% by volume. RMSE of 0.0489 is about 4.89 percentage points of volumetric water content. F1 is the harmonic mean of precision and recall. It is not a percent accuracy score. The planned map's R² was −0.048, so its squared error exceeded that of a constant map using the true field mean. That mean is available to the evaluator.

**Can we trust the uncertainty?** Only about 87.4% of the simulated cells fell inside the nominal 95% band on the planned run. The model is overconfident on this example. Drip lines and lane-centre samples can have very different moisture levels. Paired samples across a row are a direct test of this effect.

**Where did 712.2 L come from?** The first zone covers 35 × 1.5 = 52.5 m². The model uses a 0.15 m root depth and a conservative deficit of roughly 0.0904 m³/m³. The product times 1,000 gives about 712 L. The code uses unrounded inputs. Its trigger, target of 0.234 and assumed root depth need local review. The demo probe layer is only 0.10 m deep.

**Can this save water?** We have no metered field comparison. The cost function penalises each missing litre three times as heavily as an extra litre. That choice favours caution and can lead to excess application. Compare metered litres, soil response and yield against the grower's practice before making a claim.

**Why build a rover if a person can walk?** The next experiment uses the same planner with a handheld probe. Compare detection per minute and operator effort with a fixed grid. Rover fabrication is justified only if repeat surveys and labour savings make it worthwhile.

**How was the farmer need validated?** The project has interview prompts. Present the problem as a hypothesis until farmers describe specific incidents, time spent, and current workarounds. Ask when they last found a blocked emitter, how they detected it, and what they did next.

**What do you need from the department?** A faculty supervisor, access to a staked tomato plot with permission, a soil lab and a sampling day. The student kit estimate is ₹18,000–₹24,000 before quotations. It excludes full rover fabrication. First test 120–150 attempts and 15–20 paired reference cores. Reserve independent samples to evaluate the fit.

## Suggested delivery

Allow about nine minutes before discussion. Use slides 1–5 for the problem and method, slide 6 for one demonstration, slides 7–11 for evidence and competing approaches, and slides 12–13 for the pilot request. Slides 14–15 are available for questions. Close with slide 16.

If all five members speak, one can introduce the grower problem, one explain planning, one operate the app, one interpret the results and one cover hardware feasibility and the ask. Use [the engineering review](IDT_REVIEW.md) for sources, limitations and the implementation record.