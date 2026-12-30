// Optional workstation UI smoke test. Use a separate, empty demo database.
const {chromium}=require("playwright");
(async()=>{
  const browser=await chromium.launch({headless:true,channel:process.env.BROWSER_CHANNEL||undefined});
  try{
    const page=await browser.newPage({viewport:{width:1440,height:940}});
    page.setDefaultTimeout(15000);
    page.on("pageerror",e=>console.error(e));
    await page.goto("http://127.0.0.1:9181");
    await page.fill("#token",process.env.REVIEW_KEY);
    await page.click("#login button");
    await page.waitForSelector("#msg:text('已连接')");
    await page.click("#create button");
    await page.waitForSelector("#detail blockquote");
    await page.selectOption("#team","VISION");
    await page.fill("#comment","已核对样图编号");
    await page.click("#action");
    await page.waitForSelector("#action:text('确认完工')");
    await page.fill("#comment","已收到班组反馈");
    await page.click("#action");
    await page.waitForSelector("#detail b:text('已结案')");
    await page.click("#create button");
    await page.waitForSelector("#dismiss:visible");
    await page.fill("#comment","重复报障已恢复");
    page.once("dialog",d=>d.accept());
    await page.click("#dismiss");
    await page.waitForSelector("#detail p:text('无需派单')");
    for(const width of [1440,390]){
      await page.setViewportSize({width,height:940});
      if(await page.evaluate(()=>document.body.scrollWidth>innerWidth))throw Error("overflow "+width);
    }
    console.log("UI workflow passed");
  }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
