// TeX -> SVG (MathJax). Usage: node tex2svg.js '<tex>' [display|inline]
const { mathjax } = require('mathjax-full/js/mathjax.js');
const { TeX } = require('mathjax-full/js/input/tex.js');
const { SVG } = require('mathjax-full/js/output/svg.js');
const { liteAdaptor } = require('mathjax-full/js/adaptors/liteAdaptor.js');
const { RegisterHTMLHandler } = require('mathjax-full/js/handlers/html.js');
const { AllPackages } = require('mathjax-full/js/input/tex/AllPackages.js');

const adaptor = liteAdaptor();
RegisterHTMLHandler(adaptor);
const tex = new TeX({ packages: [...AllPackages].sort() });
const svg = new SVG({ fontCache: 'local' });
const html = mathjax.document('', { InputJax: tex, OutputJax: svg });

const [src, mode] = [process.argv[2], process.argv[3] || 'display'];
const node = html.convert(src, { display: mode === 'display' });
process.stdout.write(adaptor.outerHTML(node));
