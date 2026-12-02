# AGTDYNAMICS ThermoCalc

A web-based thermodynamics calculator built with Python, FastAPI and JavaScript.

**Author:** Abiodun Grace Aiyedun

![ThermoCalc screenshot: adiabatic expansion of steam](screenshot.png)

## What it does

You choose a working fluid and a process, enter the initial state, and ThermoCalc calculates the final state and the energy transfers. It draws the P–V and T–S diagrams, including the saturation dome for steam.

- **Fluids:** air and methane (ideal gas), and steam (real fluid via CoolProp, including wet steam using the dryness fraction)
- **Processes:** constant volume, constant pressure, isothermal, adiabatic (isentropic) and polytropic
- **Results:** final pressure, temperature and volume, work, heat, ΔU, ΔH, ΔS and the steam quality x₂

## How it's built

| Part | Technology |
|---|---|
| Calculation engine | Python, NumPy, CoolProp (`AGTD_Engine.py`) |
| Backend API | FastAPI, Pydantic (`AGTD_API_Server.py`, `POST /calculate`) |
| Front end | HTML, CSS, JavaScript, Plotly (`AGTD_web_interface/`) |

## How to run

```
pip install coolprop fastapi uvicorn numpy
python -m uvicorn AGTD_API_Server:app --reload
```

Then open http://127.0.0.1:8000 in your browser. The graphs need an internet connection to load Plotly.

## Version history

See [CHANGES.md](CHANGES.md) for the fixes in v1.1.
