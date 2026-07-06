import datetime
import numpy as np
from typing import Optional

def parse_date(date_val) -> datetime.date:
    """
    Parse date value into a datetime.date object.
    """
    if isinstance(date_val, datetime.date):
        if isinstance(date_val, datetime.datetime):
            return date_val.date()
        return date_val
    if isinstance(date_val, str):
        # Handle ISO format dates like '2026-07-02' or '2026-07-02 00:00:00.0'
        clean_str = date_val.split()[0]
        return datetime.datetime.strptime(clean_str, "%Y-%m-%d").date()
    raise ValueError(f"Invalid date format: {date_val}")

def estimate_coupon_period(cashflows: list) -> float:
    """
    Estimate the average days between coupon payments from cashflow list.
    Default fallback is 182.5 days (semi-annual).
    """
    if len(cashflows) < 2:
        return 182.5
    
    dates = [parse_date(cf["fecha"]) for cf in cashflows]
    diffs = [(dates[i] - dates[i-1]).days for i in range(1, len(dates))]
    return float(np.mean(diffs))

def get_bond_state(valuation_date, cashflows: list, emission_date=None) -> dict:
    """
    Calculate the technical state of the bond at a given valuation date.
    
    Returns a dict with:
      - 'matured': bool
      - 'residual_capital': float
      - 'accrued_interest': float
      - 'technical_value': float
      - 'prev_coupon_date': datetime.date or None
      - 'next_coupon_date': datetime.date or None
      - 'days_in_period': int
      - 'days_accrued': int
    """
    val_date = parse_date(valuation_date)
    
    # Sort cashflows by date
    sorted_cfs = sorted(cashflows, key=lambda cf: parse_date(cf["fecha"]))
    
    if not sorted_cfs:
        return {
            "matured": True,
            "residual_capital": 0.0,
            "accrued_interest": 0.0,
            "technical_value": 0.0,
            "prev_coupon_date": None,
            "next_coupon_date": None,
            "days_in_period": 0,
            "days_accrued": 0
        }
        
    # Filter future cashflows (strictly after valuation date)
    future_cfs = [cf for cf in sorted_cfs if parse_date(cf["fecha"]) > val_date]
    
    if not future_cfs:
        # Bond has matured
        return {
            "matured": True,
            "residual_capital": 0.0,
            "accrued_interest": 0.0,
            "technical_value": 0.0,
            "prev_coupon_date": None,
            "next_coupon_date": None,
            "days_in_period": 0,
            "days_accrued": 0
        }
        
    next_cf = future_cfs[0]
    next_date = parse_date(next_cf["fecha"])
    
    # Find the index of the next cashflow in the sorted list
    idx = sorted_cfs.index(next_cf)
    
    # Determine the previous coupon/payment date
    if idx > 0:
        prev_date = parse_date(sorted_cfs[idx - 1]["fecha"])
    elif emission_date:
        try:
            prev_date = parse_date(emission_date)
        except Exception:
            avg_p = estimate_coupon_period(sorted_cfs)
            prev_date = next_date - datetime.timedelta(days=int(avg_p))
    else:
        avg_p = estimate_coupon_period(sorted_cfs)
        prev_date = next_date - datetime.timedelta(days=int(avg_p))
        
    days_in_period = (next_date - prev_date).days
    days_accrued = (val_date - prev_date).days
    
    # Capital residual in this period is the capital before the next amortization payment
    residual_capital = next_cf["capital_previo"]
    
    # Accrued interest
    coupon_renta = next_cf["renta"]
    if days_in_period > 0 and days_accrued > 0:
        accrued_interest = coupon_renta * (days_accrued / days_in_period)
    else:
        accrued_interest = 0.0
        
    technical_value = residual_capital + accrued_interest
    
    return {
        "matured": False,
        "residual_capital": residual_capital,
        "accrued_interest": accrued_interest,
        "technical_value": technical_value,
        "prev_coupon_date": prev_date,
        "next_coupon_date": next_date,
        "days_in_period": days_in_period,
        "days_accrued": days_accrued
    }

def calculate_parity(dirty_price: float, technical_value: float) -> float:
    if technical_value <= 0:
        return 0.0
    return (dirty_price / technical_value) * 100.0

def bond_price_from_yield(ytm: float, valuation_date, cashflows: list, compounding="annual") -> float:
    """
    Calculate the dirty price of the bond given its Yield to Maturity (YTM).
    """
    val_date = parse_date(valuation_date)
    future_cfs = [cf for cf in cashflows if parse_date(cf["fecha"]) > val_date]
    
    if not future_cfs:
        return 0.0
        
    price = 0.0
    for cf in future_cfs:
        cf_date = parse_date(cf["fecha"])
        t_years = (cf_date - val_date).days / 365.0
        flow = cf["flujo"]
        
        if compounding == "annual":
            price += flow / ((1.0 + ytm) ** t_years)
        elif compounding == "semiannual":
            price += flow / ((1.0 + ytm / 2.0) ** (2.0 * t_years))
        else:
            raise ValueError("Compounding must be 'annual' or 'semiannual'")
            
    return price

def solve_ytm(dirty_price: float, valuation_date, cashflows: list, compounding="annual") -> Optional[float]:
    """
    Solve for Yield to Maturity (YTM) given a dirty price using numerical solver.
    """
    val_date = parse_date(valuation_date)
    future_cfs = [cf for cf in cashflows if parse_date(cf["fecha"]) > val_date]
    
    if not future_cfs or dirty_price <= 0:
        return None
        
    # Sum of future cashflows
    total_inflow = sum(cf["flujo"] for cf in future_cfs)
    if total_inflow <= dirty_price:
        # Negative yield or default case, let's allow negative yields but bound it
        pass
        
    # Define objective function: f(y) = price_from_yield(y) - dirty_price
    def f(y):
        return bond_price_from_yield(y, val_date, future_cfs, compounding) - dirty_price
        
    # Numerical solver using Secant Method
    # Choose initial guesses
    y0 = 0.05
    y1 = 0.10
    
    f0 = f(y0)
    f1 = f(y1)
    
    tol = 1e-8
    max_iter = 100
    
    for _ in range(max_iter):
        if abs(f1 - f0) < 1e-12:
            break
            
        # Secant step
        y_next = y1 - f1 * (y1 - y0) / (f1 - f0)
        
        # Keep y_next in a reasonable financial bound to avoid overflow
        if y_next < -0.99:
            y_next = -0.95
        elif y_next > 10.0:
            y_next = 10.0
            
        y0, y1 = y1, y_next
        f0 = f(y0)
        f1 = f(y1)
        
        if abs(f1) < tol:
            return float(y1)
            
    # Bisection fallback if secant fails to hit tolerance
    # Search range from -0.9 to +5.0
    a, b = -0.90, 5.0
    fa, fb = f(a), f(b)
    
    if fa * fb > 0:
        # If signs are the same, expand bounds
        b = 10.0
        fb = f(b)
        if fa * fb > 0:
            return float(y1)  # return secant guess as best effort
            
    for _ in range(50):
        mid = (a + b) / 2.0
        fmid = f(mid)
        if abs(fmid) < tol:
            return float(mid)
        if fa * fmid < 0:
            b = mid
            fb = fmid
        else:
            a = mid
            fa = fmid
            
    return float((a + b) / 2.0)

def calculate_duration_and_convexity(dirty_price: float, ytm: Optional[float], valuation_date, cashflows: list, compounding="annual") -> dict:
    """
    Calculate Macaulay Duration, Modified Duration, and Convexity.
    
    Returns a dict with:
      - 'macaulay_duration': float (in years)
      - 'modified_duration': float (in years)
      - 'convexity': float
    """
    val_date = parse_date(valuation_date)
    future_cfs = [cf for cf in cashflows if parse_date(cf["fecha"]) > val_date]
    
    if not future_cfs or dirty_price <= 0 or ytm is None:
        return {
            "macaulay_duration": 0.0,
            "modified_duration": 0.0,
            "convexity": 0.0
        }
        
    macaulay_duration = 0.0
    convexity = 0.0
    
    for cf in future_cfs:
        cf_date = parse_date(cf["fecha"])
        t_years = (cf_date - val_date).days / 365.0
        flow = cf["flujo"]
        
        if compounding == "annual":
            term = flow / ((1.0 + ytm) ** t_years)
            macaulay_duration += term * t_years
            convexity += term * t_years * (t_years + 1.0)
        elif compounding == "semiannual":
            term = flow / ((1.0 + ytm / 2.0) ** (2.0 * t_years))
            macaulay_duration += term * t_years
            convexity += term * t_years * (t_years + 0.5)
            
    # Divide by dirty price
    macaulay_duration /= dirty_price
    
    if compounding == "annual":
        modified_duration = macaulay_duration / (1.0 + ytm)
        convexity = (convexity / dirty_price) / ((1.0 + ytm) ** 2)
    elif compounding == "semiannual":
        modified_duration = macaulay_duration / (1.0 + ytm / 2.0)
        # For semiannual, the standard convexity is: d2P/dy2 * 1/P
        convexity = (convexity / dirty_price) / ((1.0 + ytm / 2.0) ** 2)
        
    return {
        "macaulay_duration": float(macaulay_duration),
        "modified_duration": float(modified_duration),
        "convexity": float(convexity)
    }

def clean_to_dirty_price(clean_price: float, accrued_interest: float) -> float:
    """
    Convert Clean Price to Dirty Price by adding accrued interest.
    """
    return clean_price + accrued_interest

def dirty_to_clean_price(dirty_price: float, accrued_interest: float) -> float:
    """
    Convert Dirty Price to Clean Price by subtracting accrued interest.
    """
    return dirty_price - accrued_interest
