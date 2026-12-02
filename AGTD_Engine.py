# 240404509_ABIODUN
# AGTDYNAMICS_ThermoCalc
# AGTD_Engine.py (The Thermodynamic Engine)
#
# Sign convention used throughout (first law for a closed system):
#   Q = dU + W,  W = integral(P dV)
#   W > 0 : work done BY the fluid (expansion)
#   Q > 0 : heat added TO the fluid

import numpy as np
from typing import Dict, Any, List, Optional
import CoolProp.CoolProp as CP

# numpy.trapz was renamed numpy.trapezoid in NumPy 2.0 (trapz is deprecated).
# trapezoid is used for the numerical integration of work (W = integral P dV) for real fluids.
try:
    from numpy import trapezoid
except ImportError:  # older NumPy
    from numpy import trapz as trapezoid

# --- UNIVERSAL CONSTANTS & GAS PROPERTIES ---
GAS_PROPERTIES = {
    # Constants for Air
    'air': {
        'R': 287.0,     # Specific Gas Constant (J/kg*K)
        'Cv': 718.0,    # Specific Heat at Constant Volume (J/kg*K)
        'Cp': 1005.0,   # Specific Heat at Constant Pressure (J/kg*K)
    },
    # Constants for Methane
    'methane': {
        'R': 518.3,     # Specific Gas Constant (J/kg*K)
        'Cv': 1735.0,   # Specific Heat at Constant Volume (J/kg*K)
        'Cp': 2253.3,   # Specific Heat at Constant Pressure (J/kg*K)
    }
}
# Adiabatic Index gamma = Cp/Cv, computed so it always agrees with Cp and Cv
# (air -> 1.400, methane -> 1.299)
for _props in GAS_PROPERTIES.values():
    _props['gamma'] = _props['Cp'] / _props['Cv']

NUM_POINTS = 50         # Number of points for smooth ideal-gas graphs
NUM_POINTS_STEAM = 100  # Steam uses more points so the trapezoidal work integral is accurate
DEFAULT_P_RATIO = 2.5   # Used for constant-volume processes when no P2 is given
STEAM = "Water"


def convert_input_units(data: Dict[str, Any]) -> Dict[str, Any]:
    """Converts input units (bar/C) to SI (Pa/K) and gathers constants."""

    T1_K = data['T1'] + 273.15      # Convert Celsius to Kelvin
    P1_Pa = data['P1'] * 1e5        # Convert bar to Pascals
    mass = data.get('mass') or 1.0  # mass default value of 1.0 kg instead of crashing

    fluid = data['fluid']
    props = GAS_PROPERTIES.get(fluid, {})

    V1 = data.get('V1')             # Optional: computed from the state if left out
    V_final = data.get('V_final')
    if V_final is None and V1 is not None:
        V_final = V1 * 2.5          # Use this default for the final volume if not explicitly set
    poly_index = data.get('poly_index')

    return {
        'P1_Pa': P1_Pa, 'T1_K': T1_K, 'V1': V1, 'mass': mass,
        'R_spec': props.get('R', 0), 'Cv': props.get('Cv', 0), 'Cp': props.get('Cp', 0),
        'gamma': props.get('gamma', 0), 'fluid': fluid, 'process': data['process'],
        'V_final': V_final, 'poly_index': 1.4 if poly_index is None else poly_index
    }


def _check_V1(V1_entered, V1_state, label):
    """State 1 is fixed by mass + P1 + T1 (or x). If the user also typed V1 and it
    disagrees, use the consistent value and tell them why."""
    warnings = []
    if V1_entered is None:
        warnings.append(f"V1 was not entered, so it was calculated from the state: V1 = {V1_state:.5g} m³.")
    elif abs(V1_entered - V1_state) / V1_state > 0.01:
        warnings.append(
            f"The entered V1 = {V1_entered:.5g} m³ is not consistent with the mass, P1 and T1 "
            f"({label} gives V1 = {V1_state:.5g} m³). The consistent value was used."
        )
    return warnings


def _final_state(T1_K, T2_K, P2_Pa, V2, mass, W, Q, dS, dU, dH, x2=None):
    """Builds the result dictionary in display units (C, bar, kJ)."""
    return {
        'T2_C': T2_K - 273.15, 'P2_bar': P2_Pa / 1e5, 'V2_m3': V2,
        'v2_m3_kg': V2 / mass,
        'W_kJ': W / 1000, 'Q_kJ': Q / 1000, 'dS_kJ_K': dS / 1000,
        'dU_kJ': dU / 1000, 'dH_kJ': dH / 1000,
        'x2_final': x2,
    }

# --- IDEAL GAS PROCESS CALCULATIONS (For the 5 Processes) ---

def _calc_iso_vol(P1_Pa, T1_K, V1, mass, Cv, Cp, P2_Pa):
    """Calculates constant volume process (isochoric)."""
    P_points = np.linspace(P1_Pa, P2_Pa, NUM_POINTS)
    T_points = T1_K * (P_points / P1_Pa)  # P2/P1 = T2/T1 (Ideal Gas Relation)
    T2_K = T_points[-1]

    # Delta S = m*Cv*ln(T2/T1)
    S_points = mass * Cv * np.log(T_points / T1_K)

    W = 0.0                       # W = integral(P dV), dV=0
    dU = mass * Cv * (T2_K - T1_K)
    Q = dU                        # Q = delta U = m*Cv*delta T

    final = _final_state(T1_K, T2_K, P2_Pa, V1, mass, W, Q, S_points[-1], dU,
                         mass * Cp * (T2_K - T1_K))
    return np.full(NUM_POINTS, V1), P_points, T_points, S_points, final


def _calc_iso_pres(P1_Pa, T1_K, V_points, mass, Cv, Cp):
    """Calculates constant pressure process (isobaric)."""
    V1, V_final = V_points[0], V_points[-1]
    T_points = T1_K * (V_points / V1)  # V2/V1 = T2/T1
    T2_K = T_points[-1]

    # Delta S = m*Cp*ln(T2/T1)
    S_points = mass * Cp * np.log(T_points / T1_K)

    W = P1_Pa * (V_final - V1)         # W = P * delta V
    dH = mass * Cp * (T2_K - T1_K)
    Q = dH                             # Q = delta H = m*Cp*delta T

    final = _final_state(T1_K, T2_K, P1_Pa, V_final, mass, W, Q, S_points[-1],
                         mass * Cv * (T2_K - T1_K), dH)
    # P-points is fixed at P1_Pa for plotting
    return np.full_like(V_points, P1_Pa), T_points, S_points, final


def _calc_isothermal(P1_Pa, T1_K, V_points, mass, R_spec):
    """Calculates constant temperature process (isothermal)."""
    V1, V_final = V_points[0], V_points[-1]
    T_points = np.full_like(V_points, T1_K)  # T is constant
    P_points = P1_Pa * (V1 / V_points)        # P*V = constant

    # Delta S = m*R*ln(V2/V1)
    S_points = mass * R_spec * np.log(V_points / V1)

    W = P1_Pa * V1 * np.log(V_final / V1)  # W = P1*V1*ln(V2/V1)
    Q = W                                  # Q = W since delta U = 0

    final = _final_state(T1_K, T1_K, P_points[-1], V_final, mass, W, Q, S_points[-1], 0.0, 0.0)
    return P_points, T_points, S_points, final


def _calc_adiabatic(P1_Pa, T1_K, V_points, mass, gamma, Cv, Cp):
    """Calculates reversible adiabatic (isentropic) process."""
    V1, V_final = V_points[0], V_points[-1]

    P_points = P1_Pa * np.power(V1 / V_points, gamma)      # P*V^gamma = constant
    T_points = T1_K * np.power(V1 / V_points, gamma - 1)  # T*V^(gamma-1) = constant
    T2_K = T_points[-1]

    S_points = np.zeros_like(V_points)  # Delta S = 0

    dU = mass * Cv * (T2_K - T1_K)
    W = -dU                              # W = -delta U (since Q=0)
    Q = 0.0

    final = _final_state(T1_K, T2_K, P_points[-1], V_final, mass, W, Q, 0.0, dU,
                         mass * Cp * (T2_K - T1_K))
    return P_points, T_points, S_points, final


def _calc_polytropic(P1_Pa, T1_K, V_points, mass, Cv, Cp, R_spec, gamma, n):
    """Calculates polytropic process (P*V^n = constant)."""
    if abs(n - 1.0) < 1e-9:
        # n = 1 is the isothermal process (the general formula divides by zero)
        return _calc_isothermal(P1_Pa, T1_K, V_points, mass, R_spec)

    V1, V_final = V_points[0], V_points[-1]

    P_points = P1_Pa * np.power(V1 / V_points, n)      # P*V^n = constant
    T_points = T1_K * np.power(V1 / V_points, n - 1)  # T*V^(n-1) = constant
    T2_K = T_points[-1]
    P2_Pa = P_points[-1]

    # Polytropic specific heat C_n = Cv*(gamma - n)/(1 - n), using THIS fluid's gamma
    C_n = Cv * ((gamma - n) / (1 - n))

    # Delta S = m*C_n*ln(T2/T1)
    S_points = mass * C_n * np.log(T_points / T1_K)

    W = (P1_Pa * V1 - P2_Pa * V_final) / (n - 1)
    Q = mass * C_n * (T2_K - T1_K)

    final = _final_state(T1_K, T2_K, P2_Pa, V_final, mass, W, Q, S_points[-1],
                         mass * Cv * (T2_K - T1_K), mass * Cp * (T2_K - T1_K))
    return P_points, T_points, S_points, final

# --- Ideal_gas_controller ---

def generate_ideal_gas_data(P1_Pa, T1_K, V1, mass, R_spec, Cv, Cp, gamma, V_final,
                            process_type, poly_index, P2_Pa=None):
    """Master function to calculate the P-v and T-s process data for Ideal Gases."""

    # State 1 is fixed by P1, T1 and mass; V1 must satisfy P1*V1 = m*R*T1
    V1_state = mass * R_spec * T1_K / P1_Pa
    warnings: List[str] = _check_V1(V1, V1_state, "PV = mRT")
    V1 = V1_state

    if process_type == 'constant_volume':
        if P2_Pa is None:
            P2_Pa = P1_Pa * DEFAULT_P_RATIO
            warnings.append(f"P2 was not entered, so P2 = {DEFAULT_P_RATIO} × P1 was used.")
        V_points, P_points, T_points, S_points, final = _calc_iso_vol(P1_Pa, T1_K, V1, mass, Cv, Cp, P2_Pa)
    else:
        if V_final is None:
            V_final = V1 * 2.5
        V_points = np.linspace(V1, V_final, NUM_POINTS)
        if process_type == 'constant_pressure':
            P_points, T_points, S_points, final = _calc_iso_pres(P1_Pa, T1_K, V_points, mass, Cv, Cp)
        elif process_type == 'isothermal':
            P_points, T_points, S_points, final = _calc_isothermal(P1_Pa, T1_K, V_points, mass, R_spec)
        elif process_type == 'adiabatic':
            P_points, T_points, S_points, final = _calc_adiabatic(P1_Pa, T1_K, V_points, mass, gamma, Cv, Cp)
        elif process_type == 'polytropic':
            P_points, T_points, S_points, final = _calc_polytropic(P1_Pa, T1_K, V_points, mass, Cv, Cp,
                                                                   R_spec, gamma, poly_index)
        else:
            raise ValueError(f"Invalid process type selected: '{process_type}'. Please choose one of: "
                             "constant_volume, constant_pressure, isothermal, adiabatic, or polytropic.")

    final['V1_m3'] = V1
    final['mass_kg'] = mass
    final['warnings'] = warnings

    # Prepare data for Plotly (must be lists and converted to display units)
    pv_data = {"p": (P_points / 1e5).tolist(), "v": V_points.tolist()}
    ts_data = {"t": (T_points - 273.15).tolist(), "s": (S_points / 1000).tolist(),
               "s_label": "S − S₁ (kJ/K)"}

    return pv_data, ts_data, final

# -------------------------------------------------------------
# --- REAL FLUID (STEAM) COOLPROP CALCULATION ---
# -------------------------------------------------------------
# NOTE: In CoolProp, 'V' means VISCOSITY, not specific volume.
# Specific volume is 1/density, so states are fixed with density ('Dmass').

def _steam_error(message):
    return {"p": [0], "v": [0]}, {"t": [0], "s": [0]}, {"error": True, "message": message}


def _read_state(AS) -> Dict[str, float]:
    """Reads the properties we need from a CoolProp AbstractState."""
    two_phase = AS.phase() == CP.iphase_twophase
    return {'T': AS.T(), 'P': AS.p(), 'v': 1.0 / AS.rhomass(), 's': AS.smass(),
            'u': AS.umass(), 'h': AS.hmass(), 'x': AS.Q() if two_phase else None}


def steam_saturation_dome(mass, n=120) -> Dict[str, list]:
    """Saturated liquid and vapour lines (the 'dome'), scaled by mass so it sits on
    the same total-volume / total-entropy axes as the process."""
    T_trip = CP.PropsSI('Ttriple', STEAM)
    T_crit = CP.PropsSI('Tcrit', STEAM)
    # Cluster points near the critical point where the dome curves sharply
    frac = 1 - (1 - np.linspace(0, 1, n)) ** 2
    T = T_trip + 0.01 + frac * (T_crit - 0.01 - T_trip - 0.01)

    def line(q):
        return (CP.PropsSI('P', 'T', T, 'Q', q, STEAM),
                1.0 / CP.PropsSI('Dmass', 'T', T, 'Q', q, STEAM),
                CP.PropsSI('Smass', 'T', T, 'Q', q, STEAM))

    Pf, vf, sf = line(0)
    Pg, vg, sg = line(1)
    T_all = np.concatenate([T, T[::-1]])
    return {
        "p": (np.concatenate([Pf, Pg[::-1]]) / 1e5).tolist(),
        "v": (np.concatenate([vf, vg[::-1]]) * mass).tolist(),
        "t": (T_all - 273.15).tolist(),
        "s": (np.concatenate([sf, sg[::-1]]) * mass / 1000).tolist(),
    }


def generate_steam_data(P1_Pa, T1_K, V1, mass, V_final, process_type,
                        dryness_fraction=None, P2_Pa=None, poly_index=None):
    """
    It calculates the P-v and T-s process data for Steam using CoolProp.
    State 1 is fixed by P1 and T1, or by P1 and the dryness fraction (x) if given.
    """
    AS = CP.AbstractState("HEOS", STEAM)
    warnings: List[str] = []

    # --- 1. Define Initial State (State 1) ---
    try:
        if dryness_fraction is not None:
            AS.update(CP.PQ_INPUTS, P1_Pa, dryness_fraction)
            label = "P1 and x"
        else:
            AS.update(CP.PT_INPUTS, P1_Pa, T1_K)
            label = "P1 and T1"
        st1 = _read_state(AS)
    except Exception:
        if dryness_fraction is not None:
            return _steam_error("Thermodynamic State Error: Invalid initial state defined by P1 and "
                                "Dryness Fraction (x). Check your input values.")
        return _steam_error("Thermodynamic State Error: Invalid initial state defined by P1 and T1. "
                            "If T1 is the saturation temperature at P1, the state is wet steam: "
                            "enter the dryness fraction (x) instead.")

    if dryness_fraction is not None:
        warnings.append(f"State 1 fixed by P1 and x; T1 was set to the saturation "
                        f"temperature {st1['T'] - 273.15:.2f} °C.")

    V1_state = st1['v'] * mass
    warnings += _check_V1(V1, V1_state, f"steam tables at {label}")
    v1 = st1['v']

    # --- 2. Define the path and fix each point with two independent properties ---
    N = NUM_POINTS_STEAM
    if process_type == 'constant_volume':
        if P2_Pa is None:
            P2_Pa = P1_Pa * DEFAULT_P_RATIO
            warnings.append(f"P2 was not entered, so P2 = {DEFAULT_P_RATIO} × P1 was used.")
        path = [(CP.DmassP_INPUTS, 1.0 / v1, P) for P in np.linspace(P1_Pa, P2_Pa, N)]
    else:
        if V_final is None:
            V_final = V1_state * 2.5
        v_path = np.linspace(v1, V_final / mass, N)
        if process_type == 'constant_pressure':
            path = [(CP.DmassP_INPUTS, 1.0 / v, P1_Pa) for v in v_path]
        elif process_type == 'isothermal':
            path = [(CP.DmassT_INPUTS, 1.0 / v, st1['T']) for v in v_path]
        elif process_type == 'adiabatic':
            # Reversible adiabatic = isentropic: s = s1 along the path
            path = [(CP.DmassSmass_INPUTS, 1.0 / v, st1['s']) for v in v_path]
        elif process_type == 'polytropic':
            n = 1.4 if poly_index is None else poly_index
            # P*v^n = constant, each point fixed by (density, pressure)
            path = [(CP.DmassP_INPUTS, 1.0 / v, P1_Pa * (v1 / v) ** n) for v in v_path]
        else:
            return _steam_error(f"Steam process type '{process_type}' not supported in this model.")

    # --- 3. Iterate and Calculate Path ---
    states = []
    for pair, a, b in path:
        try:
            AS.update(pair, a, b)
            states.append(_read_state(AS))
        except Exception:
            break

    if len(states) < 2:
        return _steam_error("Thermodynamic State Error: The final state defined by the inputs "
                            "(volume/pressure) is physically unreachable or outside the valid range "
                            "for Steam. Check your input values.")
    if len(states) < len(path):
        warnings.append("The path left the valid range of the steam tables, so it was stopped at the "
                        "last valid point. The final state shown is that point.")

    P_points = np.array([s['P'] for s in states])
    T_points = np.array([s['T'] for s in states])
    s_points = np.array([s['s'] for s in states])
    V_points = np.array([s['v'] for s in states]) * mass
    st2 = states[-1]

    # --- 4. Final Calculations ---
    # Work W = integral(P dV). Use the trapezoidal rule (0 for constant volume).
    W = float(trapezoid(P_points, V_points)) if process_type != 'constant_volume' else 0.0
    dU = mass * (st2['u'] - st1['u'])  # u1 comes from the state 1 definition (works for wet steam)
    dH = mass * (st2['h'] - st1['h'])
    Q = dU + W                         # First Law

    final = _final_state(st1['T'], st2['T'], st2['P'], V_points[-1], mass, W, Q,
                         mass * (st2['s'] - st1['s']), dU, dH, x2=st2['x'])
    final['x1'] = st1['x']
    final['T1_C'] = st1['T'] - 273.15
    final['V1_m3'] = V1_state
    final['mass_kg'] = mass
    final['warnings'] = warnings

    # Prepare data for plotting (absolute entropy, so the process sits correctly on the dome)
    dome = steam_saturation_dome(mass)
    pv_data = {"p": (P_points / 1e5).tolist(), "v": V_points.tolist(),
               "dome": {"p": dome["p"], "v": dome["v"]}}
    ts_data = {"t": (T_points - 273.15).tolist(), "s": (s_points * mass / 1000).tolist(),
               "s_label": "S (kJ/K)", "dome": {"t": dome["t"], "s": dome["s"]}}

    return pv_data, ts_data, final
