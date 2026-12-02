document.getElementById('calcForm').addEventListener('submit', sendCalculation);

// URL of your running FastAPI server endpoint.
// If the page is served by the FastAPI server itself, use the same address;
// if main_view.html is opened directly as a file, fall back to the local server.
const API_URL = location.protocol.startsWith('http')
    ? '/calculate'
    : 'http://127.0.0.1:8000/calculate';
const statusMessage = document.getElementById('statusMessage');
const resultsContainer = document.getElementById('results-container');
const plotsBox = document.getElementById('plots');

// Helper function to safely format numbers for display
const formatValue = (value, decimals = 3) => {
    // Check if the value is a valid number before calling toFixed
    if (typeof value === 'number' && !isNaN(value)) {
        return value.toFixed(decimals);
    }
    return 'N/A'; // Return N/A for non-numeric or invalid values
};

// Escape text from the server before putting it into the page
const escapeHTML = (text) => String(text).replace(/[&<>"']/g, c => (
    { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
));

// --- Show only the inputs that the chosen fluid and process actually use ---
function updateVisibleFields() {
    const form = document.getElementById('calcForm');
    const process = form.process.value;
    const isSteam = form.fluid.value === 'steam';
    document.getElementById('VfinalField').style.display = process === 'constant_volume' ? 'none' : '';
    document.getElementById('P2Field').style.display = process === 'constant_volume' ? '' : 'none';
    document.getElementById('polyField').style.display = process === 'polytropic' ? '' : 'none';
    document.getElementById('steamGroup').style.display = isSteam ? '' : 'none';
}
document.getElementById('fluid').addEventListener('change', updateVisibleFields);
document.getElementById('process').addEventListener('change', updateVisibleFields);
updateVisibleFields();

async function sendCalculation(event) {
    event.preventDefault(); // Stop the form from submitting
    const form = event.target;
    const process = form.process.value;
    const isSteam = form.fluid.value === 'steam';

    // Reset display and show loading status
    statusMessage.className = '';
    statusMessage.textContent = 'Processing request...';
    resultsContainer.innerHTML = '';
    plotsBox.style.display = 'none';

    const num = (field) => field.value !== '' ? parseFloat(field.value) : undefined;

    // --- 1. Construct the Data Payload (only send the fields this process uses) ---
    const data = {
        fluid: form.fluid.value,
        process: process,
        mass: parseFloat(form.mass.value),
        P1: parseFloat(form.P1.value),
        T1: parseFloat(form.T1.value),
        V1: num(form.V1),

        // Optional fields - check if they have a non-empty value before parsing
        V_final: process !== 'constant_volume' ? num(form.V_final) : undefined,
        poly_index: process === 'polytropic' ? num(form.poly_index) : undefined,
        P2: process === 'constant_volume' ? num(form.P2) : undefined,
        dryness_fraction: isSteam ? num(form.dryness_fraction) : undefined
    };

    // Remove keys with undefined values to match the Pydantic Optional fields (clean payload)
    Object.keys(data).forEach(key => data[key] === undefined && delete data[key]);

    // --- 2. Send the Request to FastAPI ---
    let response, result;
    try {
        response = await fetch(API_URL, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(data)
        });
        result = await response.json();
    } catch (error) {
        // Handle network errors (e.g., server is not running or connection refused)
        statusMessage.textContent = 'Connection Error!';
        statusMessage.className = 'error';
        resultsContainer.innerHTML = `<div class="error">
            <h4>Network Error: Could not reach server.</h4>
            <p>Ensure your server is running via the command:
            <code>python -m uvicorn AGTD_API_Server:app --reload</code>
            then open <strong>http://127.0.0.1:8000</strong></p>
        </div>`;
        console.error('Fetch error:', error);
        return;
    }

    // --- 3. Process the Response ---
    if (response.ok) {
        statusMessage.textContent = 'Calculation Successful!';
        statusMessage.className = 'success';
        displayResults(result);
    } else {
        // Handle HTTP errors (400, 422, 500) from the FastAPI server
        const detail = result.detail || 'Unknown Server Error';
        statusMessage.textContent = 'Calculation Error!';
        statusMessage.className = 'error';
        resultsContainer.innerHTML = `<div class="error">
            <h4>API Error (Status ${response.status}):</h4>
            <p><strong>Detail:</strong> ${escapeHTML(typeof detail === 'string' ? detail : JSON.stringify(detail, null, 2))}</p>
        </div>`;
    }
}

// --- Draw the P-v and T-s diagrams with Plotly ---
function drawPlots(result) {
    if (typeof Plotly === 'undefined') {
        return '<div class="error">Plots could not load (Plotly needs an internet connection). The numbers below are still correct.</div>';
    }
    const pv = result.pv_data;
    const ts = result.ts_data;
    const isSteam = result.fluid === 'steam';
    const processLine = { color: '#dc3545', width: 3 };
    const domeLine = { color: '#6c757d', width: 1.5, dash: 'dot' };
    const endMarkers = (x, y) => ({
        x: [x[0], x[x.length - 1]], y: [y[0], y[y.length - 1]],
        mode: 'markers+text', text: ['1', '2'], textposition: 'top right',
        marker: { size: 9, color: '#0056b3' }, name: 'States', showlegend: false
    });

    const pvTraces = [];
    const tsTraces = [];
    if (pv.dome) pvTraces.push({ x: pv.dome.v, y: pv.dome.p, mode: 'lines', line: domeLine, name: 'Saturation dome' });
    if (ts.dome) tsTraces.push({ x: ts.dome.s, y: ts.dome.t, mode: 'lines', line: domeLine, name: 'Saturation dome' });
    pvTraces.push({ x: pv.v, y: pv.p, mode: 'lines', line: processLine, name: 'Process' }, endMarkers(pv.v, pv.p));
    tsTraces.push({ x: ts.s, y: ts.t, mode: 'lines', line: processLine, name: 'Process' }, endMarkers(ts.s, ts.t));

    // For steam, use log axes on P-v so the dome and the process are both visible
    const pvLayout = {
        title: 'P–V Diagram',
        xaxis: { title: 'Volume V (m³)', type: isSteam ? 'log' : 'linear' },
        yaxis: { title: 'Pressure P (bar)', type: isSteam ? 'log' : 'linear' },
        margin: { t: 50, r: 20 }, legend: { orientation: 'h', y: -0.25 }
    };
    const tsLayout = {
        title: 'T–S Diagram',
        xaxis: { title: ts.s_label || 'S (kJ/K)' },
        yaxis: { title: 'Temperature T (°C)' },
        margin: { t: 50, r: 20 }, legend: { orientation: 'h', y: -0.25 }
    };
    // Zoom the steam plots to the process, while keeping the dome for reference
    if (isSteam) {
        const pad = (arr, f) => [Math.min(...arr) / f, Math.max(...arr) * f];
        const logRange = (arr) => pad(arr, 3).map(Math.log10);
        pvLayout.xaxis.range = logRange(pv.v);
        pvLayout.yaxis.range = logRange(pv.p);
    }

    plotsBox.style.display = '';
    Plotly.newPlot('pvPlot', pvTraces, pvLayout, { responsive: true });
    Plotly.newPlot('tsPlot', tsTraces, tsLayout, { responsive: true });
    return '';
}

function displayResults(result) {
    const finalState = result.final_state;
    const pvData = result.pv_data;
    const tsData = result.ts_data;
    const plotNote = drawPlots(result);

    // --- Notes from the engine (assumptions and corrections it made) ---
    const warnings = finalState.warnings || [];
    const warningsHTML = warnings.length
        ? `<div class="warning-box"><h4>Notes</h4><ul>${warnings.map(w => `<li>${escapeHTML(w)}</li>`).join('')}</ul></div>`
        : '';

    // --- Create HTML for Final State Results ---
    const finalStateHTML = `
        <div class="result-box">
            <h4>Final State Properties (State 2)</h4>
            <div class="result-property"><span>Fluid:</span><span class="value">${escapeHTML(result.fluid)}</span></div>
            <div class="result-property"><span>Process:</span><span class="value">${escapeHTML(result.process)}</span></div>
            <div class="result-property"><span>Mass m:</span><span class="value">${formatValue(finalState.mass_kg)} kg</span></div>
            <div class="result-property"><span>Initial Volume V₁ (used):</span><span class="value">${formatValue(finalState.V1_m3, 6)} m³</span></div>
            <div class="result-property"><span>Pressure P₂:</span><span class="value">${formatValue(finalState.P2_bar)} bar</span></div>
            <div class="result-property"><span>Temperature T₂:</span><span class="value">${formatValue(finalState.T2_C)} °C</span></div>
            <div class="result-property"><span>Volume V₂:</span><span class="value">${formatValue(finalState.V2_m3, 6)} m³</span></div>
            <div class="result-property"><span>Specific Volume v₂:</span><span class="value">${formatValue(finalState.v2_m3_kg, 6)} m³/kg</span></div>
        </div>
    `;

    // --- Create HTML for Energy and Plot Data ---
    const qualityText = result.fluid !== 'steam' ? 'N/A (ideal gas)'
        : (finalState.x2_final === null || finalState.x2_final === undefined)
            ? 'Single phase' : formatValue(finalState.x2_final, 3);
    const energyPlotHTML = `
        <div class="result-box">
            <h4>Energy & Plot Data Summary</h4>
            <div class="result-property"><span>Work W (by fluid):</span><span class="value">${formatValue(finalState.W_kJ)} kJ</span></div>
            <div class="result-property"><span>Heat Q (to fluid):</span><span class="value">${formatValue(finalState.Q_kJ)} kJ</span></div>
            <div class="result-property"><span>Entropy Change ΔS:</span><span class="value">${formatValue(finalState.dS_kJ_K, 5)} kJ/K</span></div>
            <div class="result-property"><span>Internal Energy ΔU:</span><span class="value">${formatValue(finalState.dU_kJ)} kJ</span></div>
            <div class="result-property"><span>Enthalpy Change ΔH:</span><span class="value">${formatValue(finalState.dH_kJ)} kJ</span></div>
            <div class="result-property"><span>Quality x₂ (Steam Only):</span><span class="value">${qualityText}</span></div>
        </div>
    `;

    // --- Create HTML for Plot Data Arrays (for debugging/further plotting) ---
    const plotDataHTML = `
        <div class="result-box plot-data-box">
            <h4>Plot Data Arrays (Raw Points)</h4>
            <p><strong>P-v (Pressure, Volume) Points:</strong></p>
            <textarea readonly style="width: 100%; height: 80px;">P (bar): [${pvData.p.map(p => formatValue(p, 4)).join(', ')}]
V (m³): [${pvData.v.map(v => formatValue(v, 5)).join(', ')}]</textarea>

            <p><strong>T-s (Temperature, Entropy) Points:</strong></p>
            <textarea readonly style="width: 100%; height: 80px;">T (°C): [${tsData.t.map(t => formatValue(t, 2)).join(', ')}]
S (kJ/K): [${tsData.s.map(s => formatValue(s, 4)).join(', ')}]</textarea>
        </div>
    `;

    // Combine all sections and inject into the results container
    resultsContainer.innerHTML = `
        ${plotNote}
        ${warningsHTML}
        <div class="result-section">
            ${finalStateHTML}
            ${energyPlotHTML}
        </div>
        <div class="result-section">
            ${plotDataHTML}
        </div>
    `;
}
