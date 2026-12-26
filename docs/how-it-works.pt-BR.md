# Como funciona

[Voltar ao README](../README.pt-BR.md) · [Read in English](how-it-works.md)

## O que é registrado

| Camada | O que é registrado |
|---|---|
| TLS | O ClientHello cru, lido antes do handshake, e os fingerprints [JA3](https://github.com/salesforce/ja3) e [JA4](https://github.com/FoxIO-LLC/ja4) dele |
| HTTP | SETTINGS, WINDOW_UPDATE, PRIORITY e ordem dos pseudo-cabeçalhos do HTTP/2 ([formato da Akamai](https://www.blackhat.com/docs/eu-17/materials/eu-17-Shuster-Passive-Fingerprinting-Of-HTTP2-Clients-wp.pdf)), ou a ordem dos cabeçalhos no HTTP/1.1 |
| JavaScript | `navigator.webdriver`, client hints do User-Agent, renderizador WebGL, plugins, `window.chrome`, tamanho da tela e da janela, fuso horário, e se os cabeçalhos concordam com o que o JavaScript vê |

## As peças

- `fplab/server.py`: um servidor TLS com threads. Ele espia o ClientHello com `MSG_PEEK`, então os bytes continuam no socket, interpreta, completa um handshake TLS normal e responde em HTTP/1.1 ou HTTP/2 (com o [h2](https://github.com/python-hyper/h2)), conforme o ALPN.
- `fplab/tls.py`: leitor do ClientHello, JA3 e JA4. O GREASE é removido, e um ClientHello dividido em vários registros é aceito.
- `fplab/http2.py`: lê os primeiros frames do cliente e decodifica o primeiro bloco de cabeçalhos com HPACK, para o fingerprint da Akamai e a ordem dos cabeçalhos.
- `fplab/page.py`: a página que os navegadores abrem. O script dela devolve os sinais do JavaScript.
- `clients/run_clients.py`: os 25 clientes, incluindo os dois navegadores abertos à mão. O `clients/puppeteer/run.ts` é o cliente do Puppeteer, em TypeScript.
- `clients/fixes.py`: as opções de abertura e a troca do User-Agent e dos Client Hints usadas pelos clientes `*-fixed`.
- `scripts/report.py`: compara cada cliente com o navegador da família dele, medição por medição, e escreve o [`results/RESULTS.md`](../results/RESULTS.md).
- `scripts/publish.py`: escreve a página pública, os dados dela e a imagem do README.

## As correções

Cada correção vai na camada em que a diferença estava:

| Camada | Diferença | Correção |
|---|---|---|
| TLS | O Chrome que vem com o Puppeteer | Abrir o Chrome instalado (`channel: "chrome"`) |
| JavaScript | `navigator.webdriver` true | `--disable-blink-features=AutomationControlled`, sem `--enable-automation` |
| JavaScript | Tela de 800×600, sem barra de tarefas | `--screen-info={0,0 1920x1080 workAreaBottom=40}` e uma janela do mesmo tamanho; Playwright e Puppeteer deixam de emular a área visível deles |
| HTTP e JavaScript | `HeadlessChrome` no User-Agent | `Network.setUserAgentOverride` por CDP, com o User-Agent **e** os Client Hints que o próprio navegador informa |

Para ler os Client Hints do navegador é preciso uma página segura: o `about:blank` inicial das ferramentas não tinha `navigator.userAgentData`. Os clientes corrigidos leem esses dados em um segundo servidor do laboratório, em outra porta, para a conexão medida ser nova: sem reaproveitar conexão HTTP/2 nem sessão TLS.

## Como rodar

Os comandos estão na [versão em inglês](how-it-works.md#run-it).

Os navegadores abertos à mão são o Google Chrome e o Firefox, nas pastas padrão do Windows. Na primeira vez, o SeleniumBase baixa para a pasta dele um chromedriver da mesma versão do Chrome instalado.

As capturas cruas ficam em `results/raw/` e não vão para o git, porque contêm a placa de vídeo, o tamanho da tela, o fuso horário e os idiomas da máquina.
