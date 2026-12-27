// Rebuild with node scripts/strategy.cjs <Affixsmith 0.35.0 root> <typescript/lib/typescript.js>
const fs=require("fs"),ts=require(process.argv[3]),root=process.argv[2];
let bundle="// Adapted from Affixsmith 0.35.0, MIT. See Affixsmith-LICENSE.txt.\nconst modules={'../lang.ts':{T:en=>en}};\n";
for(const path of ["army/fight","army/plan","temple/board","temple/rooms","temple/plan","temple/look"]){
 let file=fs.readFileSync(root+"/src/core/"+path+".ts","utf8");
 if(path==="temple/look")file=file.replace("seen: { board, tier","seen: { spots: ALL.map(i=>spot(w,i).slice(0,2)), board, tier");
 let js=ts.transpileModule(file,{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS}}).outputText;
 let name=path.split("/")[1];
 bundle+="// "+path+"\nmodules['./"+name+".ts']={};\n((exports,require)=>{\n"+js+"\n})(modules['./"+name+".ts'],k=>modules[k]);\n";
 if(path==="army/plan")bundle+="const battle=modules['./plan.ts'].planArmy;\n";
}
fs.writeFileSync("assets/strategy.js",bundle);
