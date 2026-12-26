const canvas = document.querySelector('#unity-canvas');
let instance;
export const send = (method, value) => instance?.SendMessage('TheDrsMenu',method,value);

export async function boot(config, progress) {
  const build = config.build;
  if (!build['Web.loader.js']) throw Error('WebGL não exportado');
  const ready = new Promise(resolve=>{
    const listen = e=>{
      if (e.detail!=='ready') return;
      window.removeEventListener('thedrs',listen);
      resolve();
    };
    window.addEventListener('thedrs',listen);
  });
  await new Promise((resolve,reject)=>{
    const script = document.createElement('script');
    script.src = build['Web.loader.js'];
    script.onload = resolve;
    script.onerror = reject;
    document.body.append(script);
  });
  instance = await window.createUnityInstance(canvas,{
    dataUrl:build['Web.data'],frameworkUrl:build['Web.framework.js'],codeUrl:build['Web.wasm'],
    streamingAssetsUrl:'/StreamingAssets',companyName:'DefaultCompany',productName:'TheDrs',
    productVersion:config.version,devicePixelRatio:Math.min(window.devicePixelRatio,1.5)
  },progress);
  await ready;
  document.body.classList.add('ready');
}

export function play(route) {
  send('LaunchMatch',route);
  canvas.focus();
}
