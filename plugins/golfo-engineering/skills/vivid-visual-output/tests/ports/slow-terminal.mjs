/** Se carga con `node --import`: la terminal acepta solo una parte de cada escritura y Node deja el resto en cola. */
for (const stream of [process.stdout, process.stderr]) stream._handle?.setBlocking?.(false);
