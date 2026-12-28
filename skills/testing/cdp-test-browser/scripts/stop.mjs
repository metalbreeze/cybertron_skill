import { config, portOpen, connectManaged, safeError, sleep } from './runtime.mjs'

let browser
try {
  const [port, ...rest] = process.argv.slice(2)
  if (rest.length > 0) throw new Error('stop只接受一个可选的端口参数；其余配置与start相同，用PROJECT_ID/PROFILE/PORT指定。')
  const c = await config(port === undefined ? process.env : { ...process.env, CDP_PORT: port })
  if (port !== undefined && !c.record && !await portOpen(c.port)) console.log(`端口${c.port}上没有浏览器。`)
  else if (!c.record && !c.compat) throw new Error('没有本项目的实例记录，未关闭任何浏览器。')
  else if (!await portOpen(c.port)) console.log('本项目测试浏览器未运行。')
  else {
    browser = await connectManaged(c)
    const session = await browser.newBrowserCDPSession()
    await session.send('Browser.close').catch(() => {})
    for (let n = 0; n < 30 && await portOpen(c.port); n++) await sleep(200)
    if (await portOpen(c.port)) throw new Error('关闭未完成；未强制结束进程。')
    console.log(JSON.stringify({ closed: true, profile: c.profile, port: c.port }))
  }
} catch (error) { console.error(safeError(error)); process.exitCode = 1 }
finally { if (browser) await browser.close().catch(() => {}) }
