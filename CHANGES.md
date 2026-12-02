# AGTDYNAMICS ThermoCalc – v1.1 changes

Run: `pip install coolprop fastapi uvicorn` then, in this folder,
`python -m uvicorn AGTD_API_Server:app --reload` and open http://127.0.0.1:8000

1. Steam fixed: CoolProp 'V' is viscosity, not specific volume. States now use density (Dmass), so all steam processes work.
2. Wet steam: u1 kept from the (P, x) state instead of recomputed from (P, T); x2 reported when the final state is wet.
3. Polytropic: C_n uses the chosen fluid's gamma (was always air's 1.4); n = 1 handled as isothermal.
4. Steam polytropic now follows P v^n = const (was treated as isentropic for any n).
5. State 1 consistency: V1 is calculated from m, P1, T1 (or x); an entered V1 that disagrees gives a note.
6. gamma computed as Cp/Cv so it matches Cp and Cv exactly (methane 1.299).
7. Results now include v2, dU, dH, x2 (the page showed N/A before).
8. numpy.trapz -> numpy.trapezoid; Pydantic v2 syntax.
9. Web page: P–V and T–S graphs (Plotly), steam saturation dome, notes box, fields shown only when needed.
10. Server: CORS enabled and the page is served by FastAPI, so one command runs everything.
