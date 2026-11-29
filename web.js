// Versión web (iPhone): las reglas de kekoblast.py se ejecutan en el navegador con Pyodide.
"use strict";
window.MotorWeb = (() => {
  const CLAVE = "keko-guardado", FICHERO = "guardado.json";

  const aviso = document.createElement("div");
  aviso.className = "capa activa";
  aviso.style.zIndex = 50;
  aviso.innerHTML = "<h2>Keko Blast</h2><div>Cargando…<br>La primera vez tarda un poco.</div>";
  document.body.appendChild(aviso);

  const listo = (async () => {
    const py = await loadPyodide({indexURL: "./"});
    const fuente = await fetch("kekoblast.py");
    if (!fuente.ok) throw new Error("falta kekoblast.py");
    py.FS.writeFile("kekoblast.py", await fuente.text());
    try {
      const guardado = localStorage.getItem(CLAVE);
      if (guardado) py.FS.writeFile(FICHERO, guardado);
    } catch (e) {}
    const juego = py.pyimport("kekoblast");
    juego.iniciar(FICHERO);
    aviso.remove();
    return {py, juego};
  })();

  listo.catch(e => {
    console.error(e);
    aviso.innerHTML = "<h2>No se pudo cargar</h2><div>Comprueba la conexión e inténtalo otra vez.</div>";
    const b = document.createElement("button");
    b.textContent = "Reintentar";
    b.onclick = () => location.reload();
    aviso.appendChild(b);
  });

  if ("serviceWorker" in navigator) navigator.serviceWorker.register("sw.js");

  // En Safari (sin instalar) se explica cómo poner el icono en el iPhone
  if (/iPhone|iPad|iPod/.test(navigator.userAgent) && !navigator.standalone) {
    const pista = document.createElement("div");
    pista.style.cssText = "font-size:13px;opacity:.8;text-align:center";
    pista.innerHTML = "Para instalarlo: botón Compartir →<br>«Añadir a pantalla de inicio»";
    document.querySelector("#menu").appendChild(pista);
  }

  return {
    async llamar(nombre, args) {
      const {py, juego} = await listo;
      const respuesta = juego.llamar(nombre, JSON.stringify(args));
      try { localStorage.setItem(CLAVE, py.FS.readFile(FICHERO, {encoding: "utf8"})); } catch (e) {}
      return JSON.parse(respuesta);
    }
  };
})();
