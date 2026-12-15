importScripts('/python/pyodide.js');

self.onmessage = async event => {
  const { source, tests } = event.data;
  try {
    const runtime = await loadPyodide({ indexURL: self.location.origin + '/python/' });
    if (/\b(import|from)\s+numpy\b/.test(source)) await runtime.loadPackage('numpy');
    const output = [];
    runtime.setStdout({batched: line => {
      if (output.length < 50) output.push(line.slice(0, 200));
    }});
    runtime.runPython(source);
    const passed = [];
    const errors = [];
    for (const expression of tests) {
      try {
        const split = expression.lastIndexOf('\n') + 1;
        passed.push(runtime.runPython(expression.slice(0, split) + 'bool(' + expression.slice(split) + ')') === true);
        errors.push('');
      } catch (failure) {
        passed.push(false);
        errors.push(failure.message.trim().split('\n').pop());
      }
    }
    self.postMessage({passed, errors, output: output.join('\n')});
  } catch (failure) {
    self.postMessage({error: failure.message.slice(-1300)});
  }
};
