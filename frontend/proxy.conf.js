// Proxy /api to the backend. Inside Docker Compose, API_PROXY_TARGET=http://api:8000.
module.exports = {
  '/api': {
    target: process.env.API_PROXY_TARGET || 'http://localhost:8000',
    secure: false,
  },
};
