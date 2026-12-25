import fs from 'fs';
import path from 'path';

const distDir = path.resolve('dist');
const indexPath = path.join(distDir, 'index.html');

if (!fs.existsSync(indexPath)) {
  console.error('postbuild: dist/index.html not found');
  process.exit(1);
}

let html = fs.readFileSync(indexPath, 'utf8');
if (!html.includes('qtwebchannel/qwebchannel.js')) {
  const tags = [
    '    <script src="qrc:///qtwebchannel/qwebchannel.js"></script>',
    '    <script src="./desktop-bridge.js"></script>',
    '  </head>',
  ].join('\n');
  html = html.replace('</head>', tags);
  fs.writeFileSync(indexPath, html, 'utf8');
}
console.log('postbuild: desktop bridge scripts injected into dist/index.html');
