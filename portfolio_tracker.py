import pandas as pd
def portfolio_tracker(positions):
    df=pd.DataFrame(positions)
    df["Investment"]=df["Quantity"]*df["Purchase Price"]
    df["Current Value"]=df["Quantity"]*df["Current Price"]
    df["P&L"]=df["Current Value"]-df["Investment"]
    total_investment=df["Investment"].sum()
    total_value=df["Current Value"].sum()
    total_pnl=df["P&L"].sum()
    return df,total_investment,total_value,total_pnl