const http = require('http')
const { stacklens, stacklensMiddleware, runWithSpan } = require('../sdk/dist/index.js')

stacklens({
  serviceId: 'payments-api',
  apiKey: process.env.STACKLENS_API_KEY || '',
  backendUrl: process.env.STACKLENS_BACKEND_URL || 'http://localhost:4001',
  flushInterval: 2000,
})

const trace = stacklensMiddleware()

const server = http.createServer((req, res) => {
  trace(req, res, async () => {
    if (req.url.startsWith('/charge')) {
      await runWithSpan('db:payments.authorize', () => sleep(60 + Math.random() * 60))

      if (Math.random() < 0.15) {
        res.writeHead(402, { 'Content-Type': 'application/json' })
        return res.end(JSON.stringify({ error: 'Card declined' }))
      }

      await runWithSpan('db:payments.capture', () => sleep(30 + Math.random() * 40))
      res.writeHead(200, { 'Content-Type': 'application/json' })
      return res.end(JSON.stringify({ status: 'charged' }))
    }

    res.writeHead(404)
    res.end(JSON.stringify({ error: 'Not found' }))
  })
})

const sleep = (ms) => new Promise(r => setTimeout(r, ms))

server.listen(5102, () => console.log('[payments-api] listening on http://localhost:5102'))
