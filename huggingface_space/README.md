---
title: SMC
emoji: 🛰️
colorFrom: gray
colorTo: gray
sdk: gradio
sdk_version: 6.32.0
python_version: '3.13'
app_file: app.py
pinned: false
short_description: Rover soil-moisture survey simulator for a tomato field
---

# SMC: soil-moisture survey simulator

AgriRover V3 drives the lanes of a simulated tomato field without touching the plants, probes
soil moisture, rebuilds a moisture map with its uncertainty, and generates per-zone drip
irrigation plans and valve schedules.

- **Simulator (`/`)**: run any of the 15 field scenarios, including five simulated India profiles (`demo.yaml`, `rover_v3.yaml`, `rover_v5.yaml`, drip, rain, monsoon, hard soil, Cook Farm) with live 3D replay and irrigation summaries.
- **Console (`/console`)**: inspect saved runs, 2x2 moisture maps, verdict rules, and download `probes.csv`, `irrigation_plan.csv`, or `valve_schedule.json`.

Source repository, India real-data R&D dossier (`docs/india_farm2sim_rd/`), and documentation:
[github.com/Auenchanters/SMC](https://github.com/Auenchanters/SMC)

This Space is deployed from the SMC repository with `scripts/deploy_huggingface_space.py`.
Do not edit files here: the next deploy overwrites them.
