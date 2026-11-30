import pandas as pd
import numpy as np
from datetime import timedelta

def generate():
    np.random.seed(42)
    dates = pd.date_range(start="2024-01-01", end="2025-12-31", freq="D")
    rows = []
    
    regions = ["North", "South", "East", "West"]
    states = ["NY", "CA", "TX", "FL", "IL", "WA"]
    categories = ["Electronics", "Clothing", "Home", "Sports"]
    products = ["Laptop", "Shirt", "Chair", "Ball", "Phone", "Pants", "Table", "Shoes"]
    channels = ["Online", "Store"]
    campaigns = ["Spring", "Summer", "Fall", "Winter", "None"]

    for d in dates:
        n = np.random.randint(15, 25)
        for _ in range(n):
            r = np.random.choice(regions)
            rev = np.random.lognormal(mean=5, sigma=0.5) * 10
            
            # Plant pattern: South drops in March 2025
            if r == "South" and d.year == 2025 and d.month == 3:
                rev *= 0.1
                
            # Weekly cycle
            if d.dayofweek in [5, 6]:
                rev *= 1.3

            c = np.random.choice(campaigns)
            cost = rev * np.random.uniform(0.4, 0.8)
            
            rows.append({
                "date": d,
                "region": r,
                "state": np.random.choice(states),
                "category": np.random.choice(categories),
                "product": np.random.choice(products),
                "channel": np.random.choice(channels),
                "units": np.random.randint(1, 5),
                "revenue": round(rev, 2),
                "cost": round(cost, 2),
                "discount": round(np.random.uniform(0, 0.3), 2),
                "campaign": c,
            })
            
    df = pd.DataFrame(rows)
    
    # Plant missing values and duplicates
    df.loc[10:15, "revenue"] = np.nan
    df = pd.concat([df, df.iloc[0:5]], ignore_index=True)
    
    df.to_csv("retail_sales_demo.csv", index=False)
    print(f"Generated {len(df)} rows.")

if __name__ == "__main__":
    generate()