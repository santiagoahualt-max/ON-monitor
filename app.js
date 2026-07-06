// Global state
let bondsData = {};
let bymaPrices = {};
let selectedTicker = "";
let selectedLine = "usd"; // "ars", "usd" (MEP), "usdc" (CCL)
let screenerChart = null;
let screenerBonds = [];

// DOM Elements
const searchInput = document.getElementById("bond-search");
const autocompleteList = document.getElementById("autocomplete-list");
const tickerPicker = document.getElementById("ticker-picker");
const valDateInput = document.getElementById("valuation-date");
const priceTypeToggle = document.getElementById("price-type-toggle");
const priceInputLabel = document.getElementById("price-input-label");
const priceInput = document.getElementById("price-input");
const autofillBtn = document.getElementById("autofill-btn");
const marketPriceHint = document.getElementById("market-price-hint");
const compoundingSelect = document.getElementById("compounding-select");

// UI Displays
const labelClean = document.getElementById("label-clean");
const labelDirty = document.getElementById("label-dirty");
const bondTitle = document.getElementById("bond-display-title");
const bondSubtitle = document.getElementById("bond-display-subtitle");
const headerMeta = document.getElementById("header-metadata");
const isinBadge = document.getElementById("isin-badge");
const lawBadge = document.getElementById("law-badge");
const currencyBadge = document.getElementById("currency-badge");

// Metrics Outputs
const ytmValue = document.getElementById("ytm-value");
const compoundingSub = document.getElementById("compounding-sub");
const macDur = document.getElementById("mac-dur");
const modDur = document.getElementById("mod-dur");
const techValue = document.getElementById("tech-value");
const residualValue = document.getElementById("residual-value");
const accruedValue = document.getElementById("accrued-value");
const accruedDays = document.getElementById("accrued-days");
const parityValue = document.getElementById("parity-value");
const convexityValue = document.getElementById("convexity-value");
const cleanOutput = document.getElementById("clean-output");
const dirtyOutput = document.getElementById("dirty-output");

// Progress Bar & Table
const progressSection = document.getElementById("progress-section");
const progressPercent = document.getElementById("progress-percent");
const progressBarFill = document.getElementById("progress-bar-fill");
const cashflowRows = document.getElementById("cashflow-rows");

// ── Financial Helper Functions ────────────────────────────────────────────

function parseDate(dateStr) {
    if (!dateStr) return null;
    const parts = dateStr.split(" ")[0].split("-");
    return new Date(Date.UTC(parseInt(parts[0]), parseInt(parts[1]) - 1, parseInt(parts[2])));
}

function estimateCouponPeriod(cashflows) {
    if (cashflows.length < 2) return 182.5;
    let totalDays = 0;
    for (let i = 1; i < cashflows.length; i++) {
        const d1 = parseDate(cashflows[i-1].fecha);
        const d2 = parseDate(cashflows[i].fecha);
        totalDays += (d2 - d1) / (1000 * 60 * 60 * 24);
    }
    return totalDays / (cashflows.length - 1);
}

function getBondState(valuationDateStr, cashflows, emissionDateStr) {
    const valDate = parseDate(valuationDateStr);
    const sortedCfs = [...cashflows].sort((a, b) => parseDate(a.fecha) - parseDate(b.fecha));
    
    if (sortedCfs.length === 0) {
        return { matured: true, residualCapital: 0, accruedInterest: 0, technicalValue: 0 };
    }
    
    // Filter future cashflows
    const futureCfs = sortedCfs.filter(cf => parseDate(cf.fecha) > valDate);
    
    if (futureCfs.length === 0) {
        return { matured: true, residualCapital: 0, accruedInterest: 0, technicalValue: 0 };
    }
    
    const nextCf = futureCfs[0];
    const nextDate = parseDate(nextCf.fecha);
    const idx = sortedCfs.indexOf(nextCf);
    
    let prevDate;
    if (idx > 0) {
        prevDate = parseDate(sortedCfs[idx - 1].fecha);
    } else if (emissionDateStr) {
        prevDate = parseDate(emissionDateStr);
    } else {
        const avgP = estimateCouponPeriod(sortedCfs);
        prevDate = new Date(nextDate.getTime() - avgP * 24 * 60 * 60 * 1000);
    }
    
    const daysInPeriod = Math.round((nextDate - prevDate) / (1000 * 60 * 60 * 24));
    const daysAccrued = Math.round((valDate - prevDate) / (1000 * 60 * 60 * 24));
    
    const residualCapital = nextCf.capital_previo;
    const couponRenta = nextCf.renta;
    
    let accruedInterest = 0;
    if (daysInPeriod > 0 && daysAccrued > 0) {
        accruedInterest = couponRenta * (daysAccrued / daysInPeriod);
    }
    
    const technicalValue = residualCapital + accruedInterest;
    
    return {
        matured: false,
        residualCapital,
        accruedInterest,
        technicalValue,
        prevCouponDate: prevDate.toISOString().split("T")[0],
        nextCouponDate: nextDate.toISOString().split("T")[0],
        daysInPeriod,
        daysAccrued
    };
}

function priceFromYield(ytm, valDate, futureCfs, compounding) {
    let price = 0.0;
    for (const cf of futureCfs) {
        const cfDate = parseDate(cf.fecha);
        const tYears = (cfDate - valDate) / (1000 * 60 * 60 * 24 * 365.0);
        const flow = cf.flujo;
        
        if (compounding === "annual") {
            price += flow / Math.pow(1.0 + ytm, tYears);
        } else {
            price += flow / Math.pow(1.0 + ytm / 2.0, 2.0 * tYears);
        }
    }
    return price;
}

function solveYTM(dirtyPrice, valDateStr, futureCfs, compounding) {
    if (dirtyPrice <= 0 || futureCfs.length === 0) return null;
    const valDate = parseDate(valDateStr);
    
    let a = -0.95;
    let b = 5.0;
    
    function f(y) {
        return priceFromYield(y, valDate, futureCfs, compounding) - dirtyPrice;
    }
    
    let fa = f(a);
    let fb = f(b);
    
    if (fa * fb > 0) {
        b = 10.0;
        fb = f(b);
        if (fa * fb > 0) {
            return null; // Search bounds failed
        }
    }
    
    const tol = 1e-8;
    for (let i = 0; i < 100; i++) {
        const mid = (a + b) / 2.0;
        const fmid = f(mid);
        if (Math.abs(fmid) < tol || (b - a) / 2.0 < tol) {
            return mid;
        }
        if (fa * fmid < 0) {
            b = mid;
            fb = fmid;
        } else {
            a = mid;
            fa = fmid;
        }
    }
    return (a + b) / 2.0;
}

function calculateDurationAndConvexity(dirtyPrice, ytm, valDateStr, futureCfs, compounding) {
    if (dirtyPrice <= 0 || ytm === null || futureCfs.length === 0) {
        return { macaulay: 0, modified: 0, convexity: 0 };
    }
    
    const valDate = parseDate(valDateStr);
    let macaulay = 0;
    let convexity = 0;
    
    for (const cf of futureCfs) {
        const cfDate = parseDate(cf.fecha);
        const tYears = (cfDate - valDate) / (1000 * 60 * 60 * 24 * 365.0);
        const flow = cf.flujo;
        
        if (compounding === "annual") {
            const term = flow / Math.pow(1.0 + ytm, tYears);
            macaulay += term * tYears;
            convexity += term * tYears * (tYears + 1.0);
        } else {
            const term = flow / Math.pow(1.0 + ytm / 2.0, 2.0 * tYears);
            macaulay += term * tYears;
            convexity += term * tYears * (tYears + 0.5);
        }
    }
    
    macaulay /= dirtyPrice;
    
    let modified = 0;
    if (compounding === "annual") {
        modified = macaulay / (1.0 + ytm);
        convexity = (convexity / dirtyPrice) / Math.pow(1.0 + ytm, 2);
    } else {
        modified = macaulay / (1.0 + ytm / 2.0);
        convexity = (convexity / dirtyPrice) / Math.pow(1.0 + ytm / 2.0, 2);
    }
    
    return { macaulay, modified, convexity };
}

function calculateParity(dirtyPrice, technicalValue) {
    if (technicalValue <= 0) return 0.0;
    return (dirtyPrice / technicalValue) * 100.0;
}

// ── Multiselect class & helpers ───────────────────────────────────────────
let multiselectEmisor = null;
let multiselectTicker = null;
let multiselectLaw = null;
let multiselectCurrency = null;

function getTickersForIssuers(selectedIssuers) {
    const issuerSet = new Set(selectedIssuers);
    const matchedTickers = [];
    for (const ticker in bondsData) {
        if (issuerSet.has(bondsData[ticker].emisor)) {
            matchedTickers.push(ticker);
        }
    }
    return matchedTickers.sort();
}

class Multiselect {
    constructor(id, options, defaults, onSelectionChange) {
        this.container = document.getElementById(id);
        this.placeholder = this.container.querySelector(".multiselect-placeholder");
        this.optionsContainer = this.container.querySelector(".multiselect-options-container");
        this.dropdown = this.container.querySelector(".multiselect-dropdown");
        this.searchInput = this.container.querySelector(".multiselect-search");
        
        this.options = options;
        this.selected = new Set(defaults);
        this.onSelectionChange = onSelectionChange;
        
        this.init();
    }
    
    init() {
        this.container.querySelector(".multiselect-select").addEventListener("click", (e) => {
            e.stopPropagation();
            document.querySelectorAll(".custom-multiselect").forEach(el => {
                if (el !== this.container) el.classList.remove("active");
            });
            this.container.classList.toggle("active");
        });
        
        this.dropdown.addEventListener("click", (e) => {
            e.stopPropagation();
        });
        
        this.renderOptions();
        
        if (this.searchInput) {
            this.searchInput.addEventListener("input", () => {
                this.filterOptions(this.searchInput.value.toUpperCase());
            });
        }
        
        const btnAll = this.dropdown.querySelector('[data-action="all"]');
        const btnNone = this.dropdown.querySelector('[data-action="none"]');
        
        if (btnAll) {
            btnAll.addEventListener("click", () => this.selectAll());
        }
        if (btnNone) {
            btnNone.addEventListener("click", () => this.selectNone());
        }
        
        this.updateLabel();
    }
    
    renderOptions() {
        this.optionsContainer.innerHTML = "";
        this.options.forEach(opt => {
            const div = document.createElement("div");
            
            const isSelected = this.selected.has(opt.value);
            div.className = `multiselect-option${isSelected ? ' selected' : ''}`;
            div.setAttribute("data-value", opt.value);
            div.innerHTML = `
                <span>${opt.label}</span>
                <span class="checkmark">✓</span>
            `;
            
            div.addEventListener("click", () => {
                if (this.selected.has(opt.value)) {
                    this.selected.delete(opt.value);
                    div.classList.remove("selected");
                } else {
                    this.selected.add(opt.value);
                    div.classList.add("selected");
                }
                this.updateLabel();
                this.onSelectionChange(Array.from(this.selected));
            });
            
            this.optionsContainer.appendChild(div);
        });
    }
    
    filterOptions(query) {
        const optionsElements = this.optionsContainer.querySelectorAll(".multiselect-option");
        optionsElements.forEach(el => {
            const txt = el.querySelector("span").textContent.toUpperCase();
            if (txt.includes(query)) {
                el.style.display = "flex";
            } else {
                el.style.display = "none";
            }
        });
    }
    
    selectAll() {
        this.optionsContainer.querySelectorAll(".multiselect-option").forEach(el => {
            if (el.style.display !== "none") {
                const val = el.getAttribute("data-value");
                el.classList.add("selected");
                this.selected.add(val);
            }
        });
        this.updateLabel();
        this.onSelectionChange(Array.from(this.selected));
    }
    
    selectNone() {
        this.optionsContainer.querySelectorAll(".multiselect-option").forEach(el => {
            if (el.style.display !== "none") {
                const val = el.getAttribute("data-value");
                el.classList.remove("selected");
                this.selected.delete(val);
            }
        });
        this.updateLabel();
        this.onSelectionChange(Array.from(this.selected));
    }
    
    updateLabel() {
        if (this.selected.size === 0) {
            this.placeholder.textContent = "Ninguno";
        } else if (this.selected.size === this.options.length) {
            this.placeholder.textContent = "Todos";
        } else {
            const selectedLabels = this.options
                .filter(opt => this.selected.has(opt.value))
                .map(opt => opt.label);
                
            if (selectedLabels.length <= 2) {
                this.placeholder.textContent = selectedLabels.join(", ");
            } else {
                const cleanLabels = selectedLabels.map(l => l.split(" S.A.")[0].split(" SOCIEDAD")[0].trim());
                if (cleanLabels.length <= 2) {
                    this.placeholder.textContent = cleanLabels.join(", ");
                } else {
                    this.placeholder.textContent = `${cleanLabels[0]}, ${cleanLabels[1]} y +${cleanLabels.length - 2}`;
                }
            }
        }
    }
    
    updateOptions(newOptions, newDefaults) {
        this.options = newOptions;
        this.selected = new Set(newDefaults);
        this.renderOptions();
        this.updateLabel();
        if (this.searchInput) {
            this.searchInput.value = "";
        }
    }
}

function matchesLawSelectionForMultiselect(bondLaw, selectedSet) {
    const lawLower = (bondLaw || "").toLowerCase();
    let matches = false;
    if (selectedSet.has("ARG")) {
        matches = matches || lawLower.includes("nacional") || 
                             lawLower.includes("local") || 
                             lawLower.includes("argentina") || 
                             lawLower.includes("arg");
    }
    if (selectedSet.has("NY")) {
        matches = matches || lawLower.includes("extranjera") || 
                             lawLower.includes("nueva york") || 
                             lawLower.includes("new york") || 
                             lawLower.includes("ny");
    }
    return matches;
}

function setupMultiselects() {
    const issuers = new Set();
    for (const ticker in bondsData) {
        if (bondsData[ticker].emisor) {
            issuers.add(bondsData[ticker].emisor);
        }
    }
    const sortedIssuers = Array.from(issuers).sort();
    const issuerOptions = sortedIssuers.map(e => ({ value: e, label: e }));
    const issuerDefaults = sortedIssuers;
    
    // Get initial tickers matching all default issuers
    const initialTickers = getTickersForIssuers(issuerDefaults);
    const tickerOptions = initialTickers.map(t => ({ value: t, label: t }));
    const tickerDefaults = initialTickers;
    
    multiselectEmisor = new Multiselect(
        "multiselect-emisor",
        issuerOptions,
        issuerDefaults,
        (selected) => {
            // Update Ticker options dynamically based on selected Emisores
            const matchedTickers = getTickersForIssuers(selected);
            const matchedOptions = matchedTickers.map(t => ({ value: t, label: t }));
            multiselectTicker.updateOptions(matchedOptions, matchedTickers);
            
            renderScreenerTable();
            updateScreenerChart();
        }
    );
    
    multiselectTicker = new Multiselect(
        "multiselect-ticker",
        tickerOptions,
        tickerDefaults,
        () => {
            renderScreenerTable();
            updateScreenerChart();
        }
    );
    
    multiselectLaw = new Multiselect(
        "multiselect-law",
        [
            { value: "ARG", label: "Ley Local (ARG)" },
            { value: "NY", label: "Ley Nueva York (NY)" }
        ],
        ["ARG", "NY"],
        () => {
            renderScreenerTable();
            updateScreenerChart();
        }
    );
    
    multiselectCurrency = new Multiselect(
        "multiselect-currency",
        [
            { value: "MEP", label: "Dólar MEP (USD)" },
            { value: "CCL", label: "Dólar Cable (USDC)" }
        ],
        ["MEP"], // Default to MEP checked, CCL unchecked
        () => {
            renderScreenerTable();
            updateScreenerChart();
        }
    );
    
    document.addEventListener("click", () => {
        document.querySelectorAll(".custom-multiselect").forEach(el => {
            el.classList.remove("active");
        });
    });
}

// ── Application Core Logic ────────────────────────────────────────────────

async function init() {
    try {
        // Fetch files from local host
        const [dictResponse, panelResponse] = await Promise.all([
            fetch("bonds_data_dictionary.json"),
            fetch("on_panel.json")
        ]);
        
        bondsData = await dictResponse.json();
        
        const panelData = await panelResponse.json();
        parseBymaPrices(panelData);
        
        // Setup Search Autocomplete
        setupSearch();
        
        // Setup Multiselect filters
        setupMultiselects();
        
        // Load default valuation date (today)
        valDateInput.value = new Date().toISOString().split("T")[0];
        
        // Auto select first bond to populate UI
        const firstTicker = Object.keys(bondsData)[0];
        if (firstTicker) {
            selectBond(firstTicker);
        }
        
    } catch (e) {
        console.error("Failed to load initial workspace data files: ", e);
        marketPriceHint.textContent = "Error al conectar con archivos de datos.";
    }
}

function parseBymaPrices(panelData) {
    for (const item of panelData) {
        const sym = item.symbol;
        if (!sym) continue;
        
        let price = parseFloat(item.trade || 0.0);
        if (price === 0.0) price = parseFloat(item.closingPrice || 0.0);
        if (price === 0.0) price = parseFloat(item.previousClosingPrice || 0.0);
        
        const ccy = item.denominationCcy || "ARS";
        const sett = item.settlementType || "2";
        
        if (!bymaPrices[sym] || (sett === "2" && price > 0.0) || bymaPrices[sym].price === 0.0) {
            bymaPrices[sym] = {
                price,
                currency: ccy,
                settlement: sett === "1" ? "CI" : "24hs"
            };
        }
    }
}

function setupSearch() {
    searchInput.addEventListener("input", function() {
        const val = this.value.toUpperCase();
        autocompleteList.innerHTML = "";
        if (!val) return false;
        
        const matches = Object.keys(bondsData).filter(ticker => {
            const info = bondsData[ticker];
            return ticker.includes(val) || 
                   info.emisor.toUpperCase().includes(val) ||
                   info.ticker_usd.includes(val) ||
                   info.ticker_usdc.includes(val);
        });
        
        matches.slice(0, 10).forEach(ticker => {
            const info = bondsData[ticker];
            const div = document.createElement("div");
            div.className = "autocomplete-item";
            div.innerHTML = `<strong>${ticker}</strong> (${info.ticker_usd} / ${info.ticker_usdc})<span class="emisor-hint">${info.emisor}</span>`;
            div.addEventListener("click", () => {
                searchInput.value = ticker;
                autocompleteList.innerHTML = "";
                selectBond(ticker);
            });
            autocompleteList.appendChild(div);
        });
    });
    
    document.addEventListener("click", function(e) {
        if (e.target !== searchInput) {
            autocompleteList.innerHTML = "";
        }
    });
}

function selectBond(ticker) {
    selectedTicker = ticker;
    const bond = bondsData[ticker];
    
    bondTitle.textContent = `${ticker} - ${bond.emisor}`;
    bondSubtitle.textContent = `Ficha técnica: Amortización ${bond.forma_amortizacion} • ${bond.interes_descripcion}`;
    
    isinBadge.textContent = bond.isin !== "Unknown" ? bond.isin : "N/A";
    lawBadge.textContent = bond.ley !== "Unknown" ? bond.ley : "N/A";
    currencyBadge.textContent = bond.moneda_liquidacion || "MEP";
    headerMeta.style.display = "flex";
    
    // Select default valuation date (if matured, suggest pre-maturity)
    const cfs = bond.cashflows;
    if (cfs.length > 0) {
        const lastCfDate = parseDate(cfs[cfs.length - 1].fecha);
        const today = new Date();
        if (today > lastCfDate) {
            // Matured, set to 6 months before first coupon
            const firstDate = parseDate(cfs[0].fecha);
            const valDefault = new Date(firstDate.getTime() - 180 * 24 * 60 * 60 * 1000);
            valDateInput.value = valDefault.toISOString().split("T")[0];
        } else {
            valDateInput.value = today.toISOString().split("T")[0];
        }
    }
    
    updateMarketPriceHints();
    autofillPrice();
    recalculate();
}

function updateMarketPriceHints() {
    const bond = bondsData[selectedTicker];
    if (!bond) return;
    
    let activeTicker = "";
    if (selectedLine === "ars") activeTicker = bond.ticker_ars;
    else if (selectedLine === "usd") activeTicker = bond.ticker_usd;
    else if (selectedLine === "usdc") activeTicker = bond.ticker_usdc;
    
    const livePrice = bymaPrices[activeTicker];
    if (livePrice && livePrice.price > 0) {
        const ccySymbol = livePrice.currency === "ARS" ? "Pesos" : "USD";
        marketPriceHint.textContent = `Precio BYMA (${activeTicker}): ${ccySymbol} ${livePrice.price.toLocaleString("es-AR", {minimumFractionDigits:2})}`;
    } else {
        marketPriceHint.textContent = "Sin cotización disponible en BYMA.";
    }
}

function autofillPrice() {
    const bond = bondsData[selectedTicker];
    if (!bond) return;
    
    let activeTicker = "";
    if (selectedLine === "ars") activeTicker = bond.ticker_ars;
    else if (selectedLine === "usd") activeTicker = bond.ticker_usd;
    else if (selectedLine === "usdc") activeTicker = bond.ticker_usdc;
    
    const livePrice = bymaPrices[activeTicker];
    if (livePrice && livePrice.price > 0) {
        priceInput.value = livePrice.price;
    } else {
        priceInput.value = 100.0;
    }
}

function recalculate() {
    const bond = bondsData[selectedTicker];
    if (!bond) return;
    
    const valDateStr = valDateInput.value;
    if (!valDateStr) return;
    
    const compounding = compoundingSelect.value;
    compoundingSub.textContent = compounding === "annual" ? "Capitalización Anual (TEA)" : "Capitalización Semestral (BEY)";
    
    // 1. Get Technical State
    const state = getBondState(valDateStr, bond.cashflows, bond.fecha_emision);
    
    if (state.matured) {
        ytmValue.textContent = "Madurado";
        macDur.textContent = "--";
        modDur.textContent = "--";
        techValue.textContent = "0.00%";
        residualValue.textContent = "0.00%";
        accruedValue.textContent = "0.00%";
        accruedDays.textContent = "0 / 0";
        parityValue.textContent = "--%";
        convexityValue.textContent = "--";
        cleanOutput.textContent = "--";
        dirtyOutput.textContent = "--";
        progressSection.style.display = "none";
        
        cashflowRows.innerHTML = `<tr><td colspan="6" class="empty-state">El bono ya ha madurado en la fecha de valuación ingresada.</td></tr>`;
        return;
    }
    
    const accrued = state.accruedInterest;
    const techVal = state.technicalValue;
    const residual = state.residualCapital;
    
    // 2. Pricing conversions
    const isDirtyInput = priceTypeToggle.checked;
    const inputVal = parseFloat(priceInput.value) || 0.0;
    
    let cleanVal = 0.0;
    let dirtyVal = 0.0;
    
    if (isDirtyInput) {
        dirtyVal = inputVal;
        cleanVal = dirtyVal - accrued;
    } else {
        cleanVal = inputVal;
        dirtyVal = cleanVal + accrued;
    }
    
    // Update Outputs
    techValue.textContent = `${techVal.toFixed(4)}%`;
    residualValue.textContent = `${residual.toFixed(4)}%`;
    accruedValue.textContent = `${accrued.toFixed(4)}%`;
    accruedDays.textContent = `${state.daysAccrued} / ${state.daysInPeriod}`;
    
    cleanOutput.textContent = `${cleanVal.toFixed(4)}`;
    dirtyOutput.textContent = `${dirtyVal.toFixed(4)}`;
    
    const parity = calculateParity(dirtyVal, techVal);
    parityValue.textContent = `${parity.toFixed(2)}%`;
    
    // 3. Solve YTM & Risk Metrics
    const futureCfs = bond.cashflows.filter(cf => parseDate(cf.fecha) > parseDate(valDateStr));
    const ytm = solveYTM(dirtyVal, valDateStr, futureCfs, compounding);
    
    if (ytm !== null) {
        ytmValue.textContent = `${(ytm * 100).toFixed(4)}%`;
        
        const metrics = calculateDurationAndConvexity(dirtyVal, ytm, valDateStr, futureCfs, compounding);
        macDur.textContent = `${metrics.macaulay.toFixed(4)} años`;
        modDur.textContent = `${metrics.modified.toFixed(4)} años`;
        convexityValue.textContent = `${metrics.convexity.toFixed(4)}`;
    } else {
        ytmValue.textContent = "Error TIR";
        macDur.textContent = "--";
        modDur.textContent = "--";
        convexityValue.textContent = "--";
    }
    
    // 4. Progress bar
    const amortPercent = 100.0 - residual;
    progressPercent.textContent = `${amortPercent.toFixed(2)}% Amortizado (Residual: ${residual.toFixed(2)}%)`;
    progressBarFill.style.width = `${amortPercent}%`;
    progressSection.style.display = "block";
    
    // 5. Render Cashflows
    cashflowRows.innerHTML = "";
    const valD = parseDate(valDateStr);
    
    futureCfs.forEach(cf => {
        const cfDate = parseDate(cf.fecha);
        const flow = cf.flujo;
        
        let pv = 0.0;
        if (ytm !== null) {
            const tYears = (cfDate - valD) / (1000 * 60 * 60 * 24 * 365.0);
            if (compounding === "annual") {
                pv = flow / Math.pow(1.0 + ytm, tYears);
            } else {
                pv = flow / Math.pow(1.0 + ytm / 2.0, 2.0 * tYears);
            }
        }
        
        const tr = document.createElement("tr");
        tr.innerHTML = `
            <td><strong>${cf.fecha}</strong></td>
            <td>${cf.capital_previo.toFixed(4)}%</td>
            <td class="${cf.amortizacion > 0 ? 'flow-amortization' : ''}">${cf.amortizacion > 0 ? cf.amortizacion.toFixed(4) + '%' : '-'}</td>
            <td class="flow-interest">${cf.renta.toFixed(4)}%</td>
            <td class="flow-total">${flow.toFixed(4)}%</td>
            <td class="flow-total" style="color: var(--accent);">${ytm !== null ? pv.toFixed(4) + '%' : 'N/A'}</td>
        `;
        cashflowRows.appendChild(tr);
    });
}

// ── Screener & Chart.js Quant Engine ──────────────────────────────────────

function matchesLawSelection(bondLaw, selectedLaw) {
    if (selectedLaw === "all") return true;
    const lawLower = (bondLaw || "").toLowerCase();
    if (selectedLaw === "ARG") {
        return lawLower.includes("nacional") || 
               lawLower.includes("local") || 
               lawLower.includes("argentina") || 
               lawLower.includes("arg");
    }
    if (selectedLaw === "NY") {
        return lawLower.includes("extranjera") || 
               lawLower.includes("nueva york") || 
               lawLower.includes("new york") || 
               lawLower.includes("ny");
    }
    return false;
}

function getBestPrice(bond) {
    const m = bymaPrices[bond.ticker_usd];
    if (m && m.price > 0) return { price: m.price, ticker: bond.ticker_usd, ccy: "MEP" };
    const c = bymaPrices[bond.ticker_usdc];
    if (c && c.price > 0) return { price: c.price, ticker: bond.ticker_usdc, ccy: "CCL" };
    const a = bymaPrices[bond.ticker_ars];
    if (a && a.price > 0) return { price: a.price, ticker: bond.ticker_ars, ccy: "ARS" };
    return { price: null, ticker: bond.ticker_usd, ccy: "MEP" };
}

function recalculateScreener() {
    const valDateStr = valDateInput.value;
    if (!valDateStr) return;
    
    const compounding = compoundingSelect.value;
    const tempBonds = [];
    
    for (const ticker in bondsData) {
        const bond = bondsData[ticker];
        const state = getBondState(valDateStr, bond.cashflows, bond.fecha_emision);
        
        if (state.matured) continue;
        
        const best = getBestPrice(bond);
        let ytm = null;
        let modDurVal = null;
        let parity = null;
        let price = best.price;
        
        if (price !== null && price > 0) {
            // Treat BYMA price as Dirty Price for consistency with the Individual Analyzer and CLI tool
            const dirtyPrice = price;
            const futureCfs = bond.cashflows.filter(cf => parseDate(cf.fecha) > parseDate(valDateStr));
            ytm = solveYTM(dirtyPrice, valDateStr, futureCfs, compounding);
            
            if (ytm !== null) {
                const metrics = calculateDurationAndConvexity(dirtyPrice, ytm, valDateStr, futureCfs, compounding);
                modDurVal = metrics.modified;
            }
            parity = calculateParity(dirtyPrice, state.technicalValue);
        }
        
        const existing = screenerBonds.find(b => b.ticker === ticker);
        const isSelected = existing ? existing.selected : (price !== null && price > 0);
        
        const monedaPago = bond.moneda_liquidacion || "MEP";
        tempBonds.push({
            ticker,
            emisor: bond.emisor,
            law: bond.ley || "N/A",
            moneda_pago: monedaPago,
            currency: best.ccy,
            price: price,
            ytm: ytm,
            duration: modDurVal,
            parity: parity,
            selected: isSelected
        });
    }
    
    screenerBonds = tempBonds;
    renderScreenerTable();
    updateScreenerChart();
}

function renderScreenerTable() {
    const tableBody = document.getElementById("screener-rows");
    if (!tableBody) return;
    tableBody.innerHTML = "";
    
    const filteredBonds = screenerBonds.filter(b => {
        const matchesSearch = multiselectEmisor.selected.has(b.emisor);
        const matchesTicker = multiselectTicker.selected.has(b.ticker);
        const matchesLaw = matchesLawSelectionForMultiselect(b.law, multiselectLaw.selected);
        const matchesCurrency = multiselectCurrency.selected.has(b.moneda_pago);
        return matchesSearch && matchesTicker && matchesLaw && matchesCurrency;
    });
    
    if (filteredBonds.length === 0) {
        tableBody.innerHTML = `<tr><td colspan="9" class="empty-state">No se encontraron bonos con los filtros seleccionados.</td></tr>`;
        return;
    }
    
    filteredBonds.forEach(b => {
        const tr = document.createElement("tr");
        tr.addEventListener("click", function(e) {
            if (e.target.classList.contains("screener-checkbox")) return;
            
            // Select and display in Individual Analyzer
            selectBond(b.ticker);
            
            // Toggle active tabs
            document.querySelectorAll(".tab-link").forEach(l => l.classList.remove("active"));
            document.querySelectorAll(".tab-panel").forEach(p => p.classList.remove("active"));
            
            document.querySelector("[data-tab='tab-individual']").classList.add("active");
            document.getElementById("tab-individual").classList.add("active");
        });
        
        const tirText = b.ytm !== null ? `${(b.ytm * 100).toFixed(4)}%` : "N/C";
        const durText = b.duration !== null ? `${b.duration.toFixed(4)}` : "N/C";
        const parityText = b.parity !== null ? `${b.parity.toFixed(2)}%` : "N/C";
        const priceText = b.price !== null ? b.price.toFixed(2) : "N/C";
        
        tr.innerHTML = `
            <td style="text-align: center;">
                <input type="checkbox" class="screener-checkbox" data-ticker="${b.ticker}" ${b.selected ? 'checked' : ''}>
            </td>
            <td><strong>${b.ticker}</strong></td>
            <td>${b.emisor}</td>
            <td><span class="badge" style="background-color: rgba(255,255,255,0.05); color: var(--text-secondary); border: none;">${b.law}</span></td>
            <td>${b.moneda_pago}</td>
            <td>${priceText}</td>
            <td class="flow-amortization" style="color: ${b.ytm !== null ? 'var(--success)' : 'var(--text-muted)'}">${tirText}</td>
            <td style="font-weight: 500;">${durText}</td>
            <td style="color: var(--warning);">${parityText}</td>
        `;
        
        const checkbox = tr.querySelector(".screener-checkbox");
        checkbox.addEventListener("change", function() {
            b.selected = this.checked;
            updateScreenerChart();
        });
        
        tableBody.appendChild(tr);
    });
}

function initScreenerChart() {
    if (screenerChart) return;
    
    const ctx = document.getElementById("yield-curve-chart").getContext("2d");
    screenerChart = new Chart(ctx, {
        type: 'scatter',
        data: {
            datasets: [{
                label: 'Bonos Corporativos',
                data: [],
                backgroundColor: 'rgba(59, 130, 246, 0.75)',
                borderColor: 'rgba(59, 130, 246, 1)',
                borderWidth: 1.5,
                pointRadius: 6,
                pointHoverRadius: 9,
                pointHitRadius: 12
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            scales: {
                x: {
                    type: 'linear',
                    position: 'bottom',
                    title: {
                        display: true,
                        text: 'Duration Modificada (Años)',
                        color: '#9CA3AF',
                        font: { family: 'Outfit', size: 12, weight: '600' }
                    },
                    grid: { color: 'rgba(255, 255, 255, 0.05)' },
                    ticks: { color: '#9CA3AF', font: { family: 'Inter', size: 11 } }
                },
                y: {
                    title: {
                        display: true,
                        text: 'TIR Anual (%)',
                        color: '#9CA3AF',
                        font: { family: 'Outfit', size: 12, weight: '600' }
                    },
                    grid: { color: 'rgba(255, 255, 255, 0.05)' },
                    ticks: { color: '#9CA3AF', font: { family: 'Inter', size: 11 } }
                }
            },
            plugins: {
                tooltip: {
                    backgroundColor: 'rgba(15, 19, 29, 0.95)',
                    titleColor: '#F3F4F6',
                    titleFont: { family: 'Outfit', size: 13, weight: '700' },
                    bodyColor: '#E5E7EB',
                    bodyFont: { family: 'Inter', size: 12 },
                    borderColor: 'rgba(255, 255, 255, 0.15)',
                    borderWidth: 1,
                    padding: 12,
                    displayColors: false,
                    callbacks: {
                        title: function(context) {
                            return context[0].raw.label;
                        },
                        label: function(context) {
                            const pt = context.raw;
                            return [
                                `Emisor: ${pt.emisor}`,
                                `TIR Anual: ${pt.y.toFixed(4)}%`,
                                `Duration Mod: ${pt.x.toFixed(4)} años`,
                                `Precio BYMA: ${pt.price !== null ? pt.price.toFixed(2) : 'N/C'}`
                            ];
                        }
                    }
                },
                legend: { display: false }
            }
        }
    });
}

function updateScreenerChart() {
    if (!screenerChart) return;
    
    const chartData = screenerBonds
        .filter(b => b.selected && b.price !== null && b.ytm !== null && b.duration !== null)
        .filter(b => {
            const matchesSearch = multiselectEmisor.selected.has(b.emisor);
            const matchesTicker = multiselectTicker.selected.has(b.ticker);
            const matchesLaw = matchesLawSelectionForMultiselect(b.law, multiselectLaw.selected);
            const matchesCurrency = multiselectCurrency.selected.has(b.moneda_pago);
            return matchesSearch && matchesTicker && matchesLaw && matchesCurrency;
        })
        .map(b => ({
            x: b.duration,
            y: b.ytm * 100,
            label: b.ticker,
            emisor: b.emisor,
            price: b.price
        }));
        
    screenerChart.data.datasets[0].data = chartData;
    screenerChart.update();
}

// ── Event Listeners ───────────────────────────────────────────────────────

// Tab toggles
const tabLinks = document.querySelectorAll(".tab-link");
const tabPanels = document.querySelectorAll(".tab-panel");

tabLinks.forEach(link => {
    link.addEventListener("click", function() {
        const tabId = this.getAttribute("data-tab");
        
        tabLinks.forEach(l => l.classList.remove("active"));
        tabPanels.forEach(p => p.classList.remove("active"));
        
        this.classList.add("active");
        document.getElementById(tabId).classList.add("active");
        
        if (tabId === "tab-screener") {
            initScreenerChart();
            recalculateScreener();
        }
    });
});

tickerPicker.addEventListener("click", function(e) {
    if (e.target.classList.contains("ticker-btn")) {
        Array.from(tickerPicker.children).forEach(btn => btn.classList.remove("active"));
        e.target.classList.add("active");
        selectedLine = e.target.getAttribute("data-type");
        
        updateMarketPriceHints();
        autofillPrice();
        recalculate();
    }
});

priceTypeToggle.addEventListener("change", function() {
    const isDirty = this.checked;
    if (isDirty) {
        labelClean.classList.remove("active");
        labelDirty.classList.add("active");
        priceInputLabel.textContent = "Precio Dirty";
        priceInput.placeholder = "Precio sucio (ej. 102.5)";
    } else {
        labelClean.classList.add("active");
        labelDirty.classList.remove("active");
        priceInputLabel.textContent = "Precio Clean";
        priceInput.placeholder = "Precio limpio (ej. 100.0)";
    }
    recalculate();
});

priceInput.addEventListener("input", recalculate);

valDateInput.addEventListener("change", () => {
    recalculate();
    if (document.getElementById("tab-screener").classList.contains("active")) {
        recalculateScreener();
    }
});

compoundingSelect.addEventListener("change", () => {
    recalculate();
    if (document.getElementById("tab-screener").classList.contains("active")) {
        recalculateScreener();
    }
});

autofillBtn.addEventListener("click", () => {
    autofillPrice();
    recalculate();
});



// Screener actions
document.getElementById("screener-select-all").addEventListener("click", () => {
    screenerBonds.forEach(b => {
        if (b.price !== null && b.price > 0) b.selected = true;
    });
    renderScreenerTable();
    updateScreenerChart();
});

document.getElementById("screener-deselect-all").addEventListener("click", () => {
    screenerBonds.forEach(b => b.selected = false);
    renderScreenerTable();
    updateScreenerChart();
});

// Run Init on load
document.addEventListener("DOMContentLoaded", init);
