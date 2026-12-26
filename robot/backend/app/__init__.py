from app.core.envload import load_env as _load_env

_load_env()  # .env anahtarları (Finnhub, Twelve Data...) ortama yüklenir; diğer modüllerden ÖNCE
