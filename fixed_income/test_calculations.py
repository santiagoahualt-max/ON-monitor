import unittest
import datetime
from fixed_income.calculator import (
    parse_date,
    get_bond_state,
    calculate_parity,
    bond_price_from_yield,
    solve_ytm,
    calculate_duration_and_convexity,
    clean_to_dirty_price,
    dirty_to_clean_price
)

class TestFixedIncomeCalculations(unittest.TestCase):
    
    def setUp(self):
        # Create a mock bond with a semi-annual coupon schedule
        # Coupon rate: 10% per year (5% semi-annual)
        # Dates: 2026-01-01 (Emission), 2026-07-01 (Coupon 1), 2027-01-01 (Maturity + Coupon 2)
        # Nominal: 100
        self.mock_cashflows = [
            {
                "fecha": "2026-07-01",
                "capital_residual": 100.0,
                "amortizacion": 0.0,
                "renta": 5.0,
                "flujo": 5.0,
                "capital_previo": 100.0
            },
            {
                "fecha": "2027-01-01",
                "capital_residual": 0.0,
                "amortizacion": 100.0,
                "renta": 5.0,
                "flujo": 105.0,
                "capital_previo": 100.0
            }
        ]
        self.emission_date = "2026-01-01"

    def test_parse_date(self):
        d1 = parse_date("2026-07-02")
        self.assertEqual(d1, datetime.date(2026, 7, 2))
        
        d2 = parse_date("2026-07-02 12:00:00")
        self.assertEqual(d2, datetime.date(2026, 7, 2))
        
        d3 = parse_date(datetime.date(2026, 7, 2))
        self.assertEqual(d3, datetime.date(2026, 7, 2))

    def test_bond_state_between_coupons(self):
        # Valuation date: 2026-04-01 (exactly halfway through the first coupon period, 90 days of 181 days)
        # Period: 2026-01-01 to 2026-07-01 (181 days)
        # Expected accrued: 5.0 * (90 / 181) = 2.4861878
        state = get_bond_state("2026-04-01", self.mock_cashflows, self.emission_date)
        
        self.assertFalse(state["matured"])
        self.assertEqual(state["residual_capital"], 100.0)
        self.assertAlmostEqual(state["accrued_interest"], 5.0 * (90.0 / 181.0), places=6)
        self.assertEqual(state["days_in_period"], 181)
        self.assertEqual(state["days_accrued"], 90)
        self.assertEqual(state["technical_value"], 100.0 + state["accrued_interest"])

    def test_bond_state_on_coupon_date(self):
        # Valuation date: 2026-07-01 (exactly coupon payment date)
        # After payment, the accrued interest is 0.0 and residual capital is the remaining (100.0)
        state = get_bond_state("2026-07-01", self.mock_cashflows, self.emission_date)
        
        self.assertFalse(state["matured"])
        self.assertEqual(state["residual_capital"], 100.0)
        self.assertEqual(state["accrued_interest"], 0.0)
        self.assertEqual(state["technical_value"], 100.0)
        self.assertEqual(state["next_coupon_date"], datetime.date(2027, 1, 1))

    def test_bond_state_matured(self):
        # Valuation date: 2027-01-02 (after maturity)
        state = get_bond_state("2027-01-02", self.mock_cashflows, self.emission_date)
        
        self.assertTrue(state["matured"])
        self.assertEqual(state["residual_capital"], 0.0)
        self.assertEqual(state["accrued_interest"], 0.0)
        self.assertEqual(state["technical_value"], 0.0)

    def test_ytm_solving(self):
        # On emission date 2026-01-01, if price is 100:
        # Under semi-annual compounding, YTM should be exactly 10.0% (0.10)
        ytm_semi = solve_ytm(100.0, "2026-01-01", self.mock_cashflows, compounding="semiannual")
        self.assertIsNotNone(ytm_semi)
        self.assertAlmostEqual(ytm_semi, 0.10, places=4)
        
        # Under annual compounding, YTM should be exactly 10.25% (0.1025)
        ytm_ann = solve_ytm(100.0, "2026-01-01", self.mock_cashflows, compounding="annual")
        self.assertIsNotNone(ytm_ann)
        self.assertAlmostEqual(ytm_ann, 0.1025, places=4)

    def test_duration_and_convexity(self):
        # Test duration on emission date 2026-01-01 with price 100, YTM 10%
        # Time to cashflows: 0.5 years and 1.0 years
        # CFs: 5.0 and 105.0
        # Discounted flows (semiannual, y = 0.10):
        # CF1 = 5 / (1.05^1) = 4.7619
        # CF2 = 105 / (1.05^2) = 95.2381
        # Total Price = 100.0
        # Macaulay Duration = (4.7619 * 0.5 + 95.2381 * 1.0) / 100 = (2.38095 + 95.2381) / 100 = 0.97619 years
        # Modified Duration = 0.97619 / 1.05 = 0.929705 years
        
        metrics = calculate_duration_and_convexity(100.0, 0.10, "2026-01-01", self.mock_cashflows, compounding="semiannual")
        
        self.assertAlmostEqual(metrics["macaulay_duration"], 0.976004, places=5)
        self.assertAlmostEqual(metrics["modified_duration"], 0.929528, places=5)
        self.assertTrue(metrics["convexity"] > 0)

    def test_clean_dirty_conversion(self):
        dirty = clean_to_dirty_price(100.0, 2.5)
        self.assertEqual(dirty, 102.5)
        
        clean = dirty_to_clean_price(102.5, 2.5)
        self.assertEqual(clean, 100.0)

if __name__ == "__main__":
    unittest.main()
