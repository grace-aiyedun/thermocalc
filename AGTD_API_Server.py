# 240404509_ABIODUN
# AGTDYNAMICS_ThermoCalc
# AGTD_API_Server.py (FastAPI Server)
#
# Run from this folder:   python -m uvicorn AGTD_API_Server:app --reload
# Then open:              http://127.0.0.1:8000

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field
from typing import Optional, Literal, Dict, Any

# --- Import Fix to ensure AGTD_Engine.py is found ---
import sys
import os
# Add the current directory to the system path so Python can find AGTD_Engine.py
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.append(BASE_DIR)

# --- Import the Thermodynamic Engine ---
from AGTD_Engine import convert_input_units, generate_ideal_gas_data, generate_steam_data

# --- 1. FastAPI App Initialization ---
app = FastAPI(
    title="AGTDYNAMICS ThermoCalc API",
    description="A service to calculate and plot thermodynamic processes (Ideal Gas and Steam).",
    version="1.1.0"
)

# Allow the web page to call the API even when main_view.html is opened directly as a file
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

# Serve the web interface from the same server, so one command runs everything
WEB_DIR = os.path.join(BASE_DIR, "AGTD_web_interface")
app.mount("/app", StaticFiles(directory=WEB_DIR, html=True), name="web")


@app.get("/", include_in_schema=False)
async def home():
    return RedirectResponse(url="/app/main_view.html")

# --- 2. Pydantic Input Model for Data Validation ---

class ThermoInput(BaseModel):
    """Defines and validates the required input parameters for the calculation."""

    model_config = ConfigDict(json_schema_extra={
        "example": {
            "fluid": "air",
            "process": "isothermal",
            "mass": 2.5,
            "P1": 1.5,
            "T1": 27.0,
            "V_final": 1.2
        }
    })

    # State 1 Inputs
    fluid: Literal["air", "methane", "steam"] = Field(..., description="The working fluid (air, methane, or steam).")
    process: Literal["constant_volume", "constant_pressure", "isothermal", "adiabatic", "polytropic"] = Field(..., description="The thermodynamic process type.")
    mass: float = Field(1.0, gt=0, description="Mass of the working fluid in kg.")
    P1: float = Field(..., gt=0, description="Initial Pressure in bar.")
    T1: float = Field(..., gt=-273.15, description="Initial Temperature in Celsius (C). Ignored for steam if a dryness fraction is given.")
    V1: Optional[float] = Field(None, gt=0, description="Initial Volume in m³ (optional). State 1 is fixed by mass, P1 and T1 (or x), so V1 is calculated; if entered, it is checked for consistency.")

    # Process-Specific Inputs (Optional)
    poly_index: Optional[float] = Field(None, description="Polytropic index 'n' for the polytropic process.")
    V_final: Optional[float] = Field(None, gt=0, description="Final Volume in m³ (required for every process except constant volume).")

    # Steam-Specific Inputs (Optional)
    dryness_fraction: Optional[float] = Field(None, ge=0, le=1, description="Initial Dryness Fraction (x) for steam (0 <= x <= 1). If provided, T1 is ignored for State 1 calculation.")
    P2: Optional[float] = Field(None, gt=0, description="Final Pressure in bar (defines the final state of a constant volume process).")

# --- 3. API Endpoint Definition ---

@app.post("/calculate", response_model=Dict[str, Any], tags=["Thermodynamics"])
async def calculate_thermo_process(data: ThermoInput):
    """
    It performs the thermodynamic calculation for the specified fluid and process,
    returning P-v and T-s plot data, and final state results.
    """

    # --- 3a. Check for Process Requirements ---
    if data.process != 'constant_volume' and data.V_final is None:
        raise HTTPException(
            status_code=400,
            detail="Final Volume (V_final) is required for pressure-volume changing processes (P-V diagrams)."
        )

    if data.process == 'polytropic' and data.poly_index is None:
        raise HTTPException(
            status_code=400,
            detail="The polytropic index (poly_index) is required for the polytropic process."
        )

    # --- 3b. Unit Conversion & Pre-processing ---
    try:
        # Convert all standard inputs to SI units (Pa, K, kg)
        input_si = convert_input_units(data.model_dump())
        P2_Pa = data.P2 * 1e5 if data.P2 is not None else None
    except Exception as e:
        # Catch unexpected errors during model or unit conversion
        raise HTTPException(status_code=500, detail=f"Input Processing Error: {e}")

    # --- 3c. Engine Call (Ideal Gas vs. Steam) ---
    try:
        if data.fluid in ["air", "methane"]:
            # Ideal Gas Calculation
            pv_data, ts_data, final_state = generate_ideal_gas_data(
                P1_Pa=input_si['P1_Pa'], T1_K=input_si['T1_K'], V1=input_si['V1'], mass=input_si['mass'],
                R_spec=input_si['R_spec'], Cv=input_si['Cv'], Cp=input_si['Cp'],
                gamma=input_si['gamma'], V_final=input_si['V_final'],
                process_type=input_si['process'], poly_index=input_si['poly_index'],
                P2_Pa=P2_Pa
            )
        elif data.fluid == "steam":
            # Steam/Real Fluid Calculation (CoolProp)
            pv_data, ts_data, final_state = generate_steam_data(
                P1_Pa=input_si['P1_Pa'], T1_K=input_si['T1_K'], V1=input_si['V1'], mass=input_si['mass'],
                V_final=input_si['V_final'], process_type=input_si['process'],
                dryness_fraction=data.dryness_fraction, P2_Pa=P2_Pa,
                poly_index=input_si['poly_index']
            )
        else:
            # This should be caught by Pydantic but serves as a final safety check
            raise ValueError("Unsupported fluid type.")

    except Exception as e:
        # Catch exceptions thrown by the calculation engine (e.g., CoolProp state errors)
        raise HTTPException(status_code=500, detail=f"Calculation Engine Error: {e}")

    # --- 3d. Check for Engine Error Flag ---
    if final_state.get('error'):
        # The engine returns a clean error message in 'final_state' for bad states
        raise HTTPException(status_code=400, detail=final_state['message'])

    # --- 3e. Return Final Results ---
    return {
        "status": "success",
        "fluid": data.fluid,
        "process": data.process,
        "pv_data": pv_data,
        "ts_data": ts_data,
        "final_state": final_state
    }
