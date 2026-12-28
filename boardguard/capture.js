// The caller selects an already open schematic session. No project writes or window changes.
const ready = await eda.sch_Document.waitForAllDocsConsistent({timeoutMs: 30000});
if (!ready || !ready.ok) throw new Error('Schematic not active or not yet consistent');
const file = await eda.sch_ManufactureData.getNetlistFile('BoardGuard', 'JLCEDA');
if (!file || !file.size) throw new Error('No netlist returned');
return {enet: await file.text()};
