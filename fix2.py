with open('/app/app/core/ticker_cache.py', 'r') as f:
    lines = f.readlines()
with open('/app/app/core/ticker_cache.py', 'w') as f:
    f.writelines(lines[:920])
