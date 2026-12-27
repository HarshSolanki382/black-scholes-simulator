import math
from scipy.stats import norm
def black_scholes(S, K, T, r, sigma):
    if T <= 0:
        C = max(S-K, 0)
        P = max(K-S, 0)
        return {"Call price": C,
            "Put price": P,
            "Delta Call": None,
            "Delta Put": None,
            "gamma": None,
            "Theta Call": None,
            "Theta Put": None,
            "Vega": None,
            "Rho Call": None,
            "Rho Put": None}
    d1=(math.log(S/K)+(r+(sigma**2)/2)*T)/(sigma*((T)**0.5))
    d2=d1-(sigma*((T)**0.5))
    C=S*(norm.cdf(d1))-K*math.exp(-r*T)*norm.cdf(d2)
    P=-S*(norm.cdf(-d1))+K*math.exp(-r*T)*norm.cdf(-d2)
    delta_call=norm.cdf(d1)
    delta_put=delta_call-1
    gamma=norm.pdf(d1)/(S*sigma*(T**0.5))
    theta_call=-(S*norm.pdf(d1)*sigma)/(2*(T**0.5))-r*K*math.exp(-r*T)*norm.cdf(d2)
    theta_put=-(S*norm.pdf(d1)*sigma)/(2*(T**0.5))+r*K*math.exp(-r*T)*norm.cdf(-d2)
    vega=S*(T**0.5)*norm.pdf(d1)
    rho_call=K*T*math.exp(-r*T)*norm.cdf(d2)
    rho_put=-K*T*math.exp(-r*T)*norm.cdf(-d2)
    return {"Call price":C,"Put price":P,"Delta Call":delta_call,
            "Delta Put":delta_put,"gamma":gamma,"Theta Call":theta_call,
            "Theta Put":theta_put,"Vega":vega,"Rho Call":rho_call,
            "Rho Put":rho_put}