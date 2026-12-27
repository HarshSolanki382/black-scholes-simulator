import numpy as np
import matplotlib.pyplot as plt
def generate_stock_prices(S0, mu, sigma, T, N, paths=1):
    dt=T/N
    all_prices=[]
    for j in range(paths):
        Z=np.random.normal(0,1,N)
        price=np.zeros(N+1)
        price[0]=S0
        for i in range(1,N+1):
            s=price[i-1]*(np.e)**((mu-((sigma)**2)/2)*dt+(sigma*(dt)**0.5)*Z[i-1])
            price[i]=s  
        all_prices.append(price)
    return np.array(all_prices)