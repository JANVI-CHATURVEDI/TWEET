// Tokenize text only. A snippet never enters the HTML parser or executes.
for (const block of document.querySelectorAll('.code-block')) {
  const code = block.querySelector('code');
  const source = code.textContent;
  const button = block.querySelector('button');
  button.onclick = async () => {
    try {
      await navigator.clipboard.writeText(source);
      button.textContent = 'Copied';
    } catch {
      window.getSelection().selectAllChildren(code);
      button.textContent = 'Select and copy';
    }
    setTimeout(() => {button.textContent = 'Copy code';}, 1600);
  };
  if (code.dataset.language === 'Plain text') continue;
  const parts = /(\/\/[^\n]*|#[^\n]*|--[^\n]*|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|\b(?:from|import|for|if|else|elif|class|new|function|const|let|var|async|await|return|in|def|public|void|static|int|float|double|true|false|null|none|while|select|where|order|by|as|join|insert|into|values|export|type|interface|try|except|catch|finally|throw|raise|yield|with|and|or|not|break|continue|\d+)\b|\b\w+(?=\s*\())/gi;
  const fragment = document.createDocumentFragment();
  source.split(parts).forEach((part,i) => {
    if (i%2===0) return fragment.append(part);
    const token = document.createElement('span');
    token.className = /^[#/-]/.test(part) ? 'comment' : /^["']/.test(part) ? 'string' : 'token';
    token.textContent = part;
    fragment.append(token);
  });
  code.replaceChildren(fragment);
}
