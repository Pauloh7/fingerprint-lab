# Achados

[Voltar ao README](../README.pt-BR.md) · [Read in English](findings.md)

Três rodadas em 26/12/2026, no Windows 11, contra o Google Chrome 159 e o Firefox 162 abertos à mão. O que segue foi igual nas três, a não ser quando o texto diz o contrário. A tabela está em [`results/RESULTS.md`](../results/RESULTS.md), em inglês.

## Rede

1. **Controlar o Chrome instalado mantém o fingerprint de rede dele.** nodriver, Selenium, SeleniumBase e Playwright com `channel="chrome"` tiveram o mesmo JA4, o mesmo fingerprint HTTP/2 e a mesma ordem de cabeçalhos do Chrome aberto à mão.
2. **Os navegadores que vêm com as ferramentas diferem no TLS.** O Chromium 151 do Playwright não tinha a extensão `0xca34`, o Chrome 160 do Puppeteer mandou a extensão `0x12e0` a mais, e o Firefox 153 do Playwright ofereceu a cifra `0xc00a` a mais. Eles também são de versões diferentes das instaladas, e não testei se a diferença vem da versão ou da compilação.
3. **O curl_cffi bate em TLS e HTTP/2.** Como `chrome`, diferiu nos cabeçalhos (um `cache-control` a mais) e no User-Agent, que diz Chrome 154 no macOS. Como `firefox`, não teve diferença.
4. **`requests` e `httpx` não batem com nenhum dos dois.** JA4, lista de cabeçalhos e User-Agent são diferentes. O `httpx` em HTTP/2 também manda SETTINGS que não batem com nenhum.

## JavaScript

5. **`navigator.webdriver` era true** no Playwright, no Selenium (com janela também) e no Puppeteer, e false no nodriver, no SeleniumBase e no Camoufox.
6. **O modo sem janela aparece na tela.** Selenium, nodriver e Puppeteer informaram 800×600, e o Playwright com o Chrome instalado informou a área visível dele, 1280×720. Nenhum tinha espaço para a barra de tarefas, que o Chrome real desta máquina tinha.
7. **O modo sem janela padrão do Playwright teve mais diferenças**, dez: `HeadlessChrome` também nos client hints, WebGL por software, 0 plugins, sem `window.chrome`, sem o cabeçalho `accept-language`, e `Notification.permission` "denied" enquanto a Permissions API dizia "prompt", entre outras.
8. **O Camoufox troca de identidade a cada abertura.** Em duas das três rodadas ele disse ser um Mac, em uma máquina Windows. O JA4 e o fingerprint HTTP/2 dele bateram com o Firefox real todas as vezes.
9. **A janela muitas vezes tem tamanho 0 quando a página carrega.** `window.outerWidth` e `outerHeight` eram 0 na maioria dos clientes de Chrome automatizado, inclusive com janela, e nunca no Chrome aberto à mão. Não é estável: o Puppeteer corrigido teve isso em uma das três rodadas, e o nodriver com janela teve nas três, mas não na rodada de 16/12/2026. Não achei a causa.

## Correções

10. **Uma correção pela metade cria uma diferença nova.** Trocar só o texto do User-Agent por CDP tirou o `HeadlessChrome`, mas o Chrome deixou de mandar `sec-ch-ua`, `sec-ch-ua-mobile` e `sec-ch-ua-platform`, e `navigator.userAgentData.brands` voltou vazio. Passar os Client Hints junto (`userAgentMetadata`) mantém tudo de acordo.
11. **As correções completas deixaram no máximo uma diferença**, a janela do achado 9. Antes delas, Selenium, Playwright e Puppeteer sem janela tinham de quatro a seis cada. [O que cada correção faz](how-it-works.pt-BR.md#as-correções).
12. **O SeleniumBase já faz quase tudo isso.** O UC Mode e o CDP Mode dele só tiveram a janela do achado 9. Sem janela, o CDP Mode informou um User-Agent `Chrome` comum e uma tela de 1920×1080 com espaço para a barra de tarefas.

## Comparado com 16/12/2026

A primeira medição foi uma rodada só, dez dias antes, com os mesmos navegadores e quase as mesmas versões das bibliotecas. 22 dos 25 clientes tiveram o mesmo resultado. Os outros três mudaram no que varia entre rodadas: o sistema que o Camoufox diz ser, e a janela do achado 9 no nodriver com janela e no Puppeteer corrigido.
