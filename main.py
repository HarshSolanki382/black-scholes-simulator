import numpy as np
import pandas as pd
from GBM import generate_stock_prices
from portfolio_tracker import portfolio_tracker
from black_scholes_model import black_scholes


def run_simulation(S0, mu, sigma, r, T, N, call_strike, legs, put_strike=None, seed=None):
    """
    Run the synthetic GBM + Black-Scholes + Portfolio simulation.
    Supports separate `call_strike` and `put_strike` (defaults to `call_strike` if omitted).
    """
    if put_strike is None:
        put_strike = call_strike

    if seed is not None:
        np.random.seed(seed)

    prices = generate_stock_prices(S0, mu, sigma, T, N, paths=1)[0]

    entry_prices = []
    for leg in legs:
        bs0 = black_scholes(prices[0], leg["Strike"], T, r, sigma)
        if leg["Type"] == "Call":
            entry_prices.append(bs0["Call price"])
        else:
            entry_prices.append(bs0["Put price"])

    history_rows = []
    snapshots = []

    for step in range(N + 1):
        S_t = prices[step]
        T_rem = max(T * (1 - step / N), 0.0)

        # Price reference Call at call_strike and reference Put at put_strike
        ref_call_bs = black_scholes(S_t, call_strike, T_rem, r, sigma)
        ref_put_bs = (
            ref_call_bs
            if put_strike == call_strike
            else black_scholes(S_t, put_strike, T_rem, r, sigma)
        )

        positions_input = []
        net_delta = net_gamma = net_theta = net_vega = net_rho = 0.0

        for i, leg in enumerate(legs):
            qty = leg["Quantity"]
            bs_leg = black_scholes(S_t, leg["Strike"], T_rem, r, sigma)

            if leg["Type"] == "Call":
                curr_price = bs_leg["Call price"]
                delta = bs_leg["Delta Call"]
                theta = bs_leg["Theta Call"]
                rho = bs_leg["Rho Call"]
            else:
                curr_price = bs_leg["Put price"]
                delta = bs_leg["Delta Put"]
                theta = bs_leg["Theta Put"]
                rho = bs_leg["Rho Put"]

            gamma = bs_leg["gamma"]
            vega = bs_leg["Vega"]

            net_delta += (delta or 0.0) * qty
            net_gamma += (gamma or 0.0) * qty
            net_theta += qty * (theta or 0.0)
            net_vega += qty * (vega or 0.0)
            net_rho += qty * (rho or 0.0)

            positions_input.append({
                "Type": leg["Type"],
                "Strike": leg["Strike"],
                "Quantity": qty,
                "Purchase Price": entry_prices[i],
                "Current Price": curr_price,
            })

        if positions_input:
            port_df, total_inv, total_val, total_pnl = portfolio_tracker(positions_input)
        else:
            port_df = pd.DataFrame(
                columns=[
                    "Type", "Strike", "Quantity", "Purchase Price",
                    "Current Price", "Investment", "Current Value", "P&L",
                ]
            )
            total_inv = total_val = total_pnl = 0.0

        snapshots.append(port_df)
        history_rows.append({
            "Step": step,
            "Time Remaining (yrs)": T_rem,
            "Stock Price": S_t,
            "Call Price": ref_call_bs["Call price"],
            "Put Price": ref_put_bs["Put price"],
            "Delta Call": ref_call_bs["Delta Call"],
            "Delta Put": ref_put_bs["Delta Put"],
            "Gamma Call": ref_call_bs["gamma"],
            "Gamma Put": ref_put_bs["gamma"],
            "Theta Call": ref_call_bs["Theta Call"],
            "Theta Put": ref_put_bs["Theta Put"],
            "Vega Call": ref_call_bs["Vega"],
            "Vega Put": ref_put_bs["Vega"],
            "Rho Call": ref_call_bs["Rho Call"],
            "Rho Put": ref_put_bs["Rho Put"],
            "Total Investment": total_inv,
            "Portfolio Value": total_val,
            "Portfolio P&L": total_pnl,
            "Net Delta": net_delta,
            "Net Gamma": net_gamma,
            "Net Theta": net_theta,
            "Net Vega": net_vega,
            "Net Rho": net_rho,
        })

    history_df = pd.DataFrame(history_rows)
    return history_df, snapshots


if __name__ == "__main__":
    sample_legs = [
        {"Type": "Call", "Strike": 1050, "Quantity": 10},
        {"Type": "Put", "Strike": 950, "Quantity": 10},
    ]
    history_df, snapshots = run_simulation(
        S0=1000, mu=0.08, sigma=0.25, r=0.05, T=1.0, N=252,
        call_strike=1050, put_strike=950, legs=sample_legs, seed=42
    )

    print("=== First 3 Days ===")
    print(history_df[["Step", "Stock Price", "Call Price", "Put Price", "Portfolio Value", "Portfolio P&L"]].head(3))

    print("\n=== Expiry Day (Day 252) ===")
    print(history_df[["Step", "Stock Price", "Call Price", "Put Price", "Portfolio Value", "Portfolio P&L"]].tail(1))

    print("\n=== Portfolio Positions on Expiry Day ===")
    print(snapshots[-1])