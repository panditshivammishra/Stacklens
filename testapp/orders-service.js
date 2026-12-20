const http = require('http')
const { stacklens, stacklensMiddleware, runWithSpan } = require('../sdk/dist/index.js')

stacklens({
  serviceId: 'orders-api',
  apiKey: process.env.STACKLENS_API_KEY || '',
  backendUrl: process.env.STACKLENS_BACKEND_URL || 'http://localhost:4001',
  flushInterval: 2000,
})

const trace = stacklensMiddleware()
const sleep = (ms) => new Promise(r => setTimeout(r, ms))

const server = http.createServer((req, res) => {
  trace(req, res, async () => {
    if (req.url.startsWith('/checkout')) {
      await runWithSpan('db:cart.load', () => sleep(20 + Math.random() * 30))

      const payment = await callPayments()

      res.writeHead(payment.ok ? 200 : 402, { 'Content-Type': 'application/json' })
      return res.end(JSON.stringify({ orderId: 'ord_' + Math.random().toString(36).slice(2, 8) }))
    }

    res.writeHead(404)
    res.end(JSON.stringify({ error: 'Not found' }))
  })
})

function callPayments() {
  return new Promise((resolve) => {
    const req = http.request(
      { hostname: 'localhost', port: 5102, path: '/charge', method: 'POST' },
      (res) => { res.resume(); res.on('end', () => resolve({ ok: res.statusCode < 400 })) }
    )
    req.on('error', () => resolve({ ok: false }))
    req.end()
  })
}

server.listen(5101, () => {
  console.log('[orders-api] listening on http://localhost:5101')
  console.log('[orders-api] firing one /checkout per second — watch http://localhost:3000')

  setInterval(() => {
    http.request({ hostname: 'localhost', port: 5101, path: '/checkout', method: 'POST' },
      (r) => r.resume()).on('error', () => {}).end()
  }, 1000)
})
