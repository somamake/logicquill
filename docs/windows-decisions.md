# Windows 対応の決定シート

状態: 2026-12-23 に案を書き、推奨どおりに 1 段目（2.1、2.2、2.6 と、2.7 のテストの直し）と 2 段目（2.3、2.4）と 3 段目（2.5）を実装した。2026-12-25 に Windows でブラウザのテストも回した。2026-12-27 に 4 段目（Windows の CI と使い方の Windows の節）を実装した。方針は「単純な実装にする」。

目的: WSL を使わずに、Windows 10 / 11 に直接入れて LogicQuill を使えるようにする。図を描く、Check、RTL、シミュレーション、AI の提案（`logicquill.py`）の全部が対象。

---

## 1. 調べたこと（2026-12-23）

Windows の Python 3.9 で、今のユニットテスト（実行 320 件）を回した。Windows には Icarus が入っていないので、Icarus を使うテストは飛ばされた。ブラウザのテストは回していない。

| 回し方 | 結果 |
|---|---|
| そのまま | 失敗 247 件。そのうち 211 件は文字コード（cp932）で読めないこと |
| UTF-8 モード（`python -X utf8`） | 失敗 14 件。シンボリックリンク 6、sh の起動 3、権限（chmod）1、Icarus が無いのに飛ばさないテスト 1、ほか 3 |

コードを読んで、テストでは見つからない問題も見つけた。

- **ブラウザ側は、パスを `/` で区切る前提で書かれている**（`frontend/app.js` の `base`、`folderOf`、`shortPath` など）。Windows のサーバーは `C:\Users\…` を返すので、ファイル名の表示や「同じフォルダに保存」が狂うはず。
- Icarus のエラーメッセージから、フォルダのパスを `/` 付きで取り除いている（`adapters/verilog.py`）。Windows では取り除かれずに残る。

## 2. 決定する項目と推奨

### 2.1 文字コード

**推奨: ファイルを読み書きする所すべてに `encoding='utf-8'` を書く。本体もテストも。**

- 日本語版 Windows の Python は、何も書かないと cp932 で読み書きする。LogicQuill のファイルはすべて UTF-8。
- UTF-8 モードを起動の .bat で付ける方法は選ばない。AI が `python logicquill.py` を直接呼ぶと付かないから。
- 本体は約 12 か所、テストは約 80 か所。どれも機械的に直せる。
- Icarus の出力は、今の `errors='replace'` のまま読む（化けても止まらない）。
- `logicquill.py` と `server.py` は、標準入力・標準出力・標準エラーを UTF-8 にする。Windows の Python は、パイプにつながると cp932 で書くので、AI が受け取る日本語が化ける（テストでは、子プロセスの出力が読めずに止まった）。
- 書き忘れは `tests/test_windows.py` が見つける（ソースを読み、encoding の無い `read_text`、`write_text`、テキストの `open` を探す）。

### 2.2 パスの区切り

**推奨: サーバーがブラウザへ返すパスは、Windows でも `/` で区切る（`C:/Users/名前/rtl-projects/a.drawio`）。**

- Windows も Python も `/` 区切りのパスを受け付ける。直すのはサーバーの 1 か所（`core/files.py` が返す所）だけで、ブラウザ側は今のままでよい。
- エラーメッセージから取り除くパスも、区切りを両方見るようにする。
- 残る制限: ドライブ直下のファイル（`C:/a.drawio`）は、ブラウザ側でフォルダが `C:` になり、正しく扱えない。ホームフォルダの外なので、`--allow C:\` を付けたときだけ起きる。直さない。

### 2.3 起動

**推奨: `install.bat` と `start.bat` を足す。中身は Python を呼ぶ数行だけ。`.sh` は今のまま残す。**

- Python は `py`（python.org の Python に付く起動用コマンド）で呼ぶ。無ければ `python` を使い、どちらも無ければ入れ方を案内する。
- PowerShell のスクリプト（.ps1）は使わない。Windows の初期設定では実行が止められているから。
- WSL のときと同じく、ブラウザは Python の `webbrowser` で開く（Windows の標準のブラウザが開く）。
- 案内に出す名前も Windows では .bat にする（「install.bat を先に実行してください」など）。
- 止めるときの Ctrl+C で、Windows は「バッチ ジョブを終了しますか (Y/N)?」と聞く。.bat の決まった動きなので、そのままにする。

### 2.4 `--command`（AI がどのフォルダからでも呼べるコマンド）

**推奨: Windows では、リンクの代わりに `logicquill.cmd`（`logicquill.py` を呼ぶ 1 行）を置く。**

- Windows では、普通の権限でシンボリックリンクを作れない（WinError 1314）。
- 置き場所は `%USERPROFILE%\.local\bin`（Linux の `~/.local/bin` に合わせる）。PATH にそのフォルダが無ければ、足し方を案内する。PATH を勝手には書き換えない（今と同じく、このフォルダの外には `--command` の 1 つしか置かない）。
- `logicquill.cmd` は、`install.bat` を実行した Python で `logicquill.py` を呼ぶ。LogicQuill が作った印の行があり、印の無い同じ名前のファイルは置き換えない。
- `logicquill.py guide` の先頭に出す呼び方は、`logicquill.cmd` から呼ばれたら `logicquill`、そうでなければ `"Python のパス" "logicquill.py のパス"`。二重引用符で囲むので、cmd、PowerShell、Git Bash のどれでもそのまま使える。

### 2.5 Icarus Verilog

**推奨: winget で入れる案内を出す。`winget install Icarus.Verilog`**

- winget は Windows 10 / 11 に標準で入っている。winget で入るのは、Windows で広く使われているインストーラー（bleyer.org の版 12）。
- 2026-12-24 に、この PC で `winget install Icarus.Verilog` を実行して確かめた。`C:\iverilog\bin` に入るが、**PATH には足されない**（winget はインストーラーを無言で動かすので、PATH に足す選択が選ばれない）。
- そこで `install.bat` は、Icarus が PATH に無いとき、winget で入れることと、`C:\iverilog\bin` を自分のユーザーの Path に足すことを案内する。`C:\iverilog\bin` に入っているのに PATH に無いときは、そう言う。
- LogicQuill が `C:\iverilog\bin` を自分で探すことはしない。どの Icarus を使っているかが、人に見えなくなるから。
- 確かめている途中で、部品のデータファイル（`$readmemh` で読む `.hex` など）を、シミュレーションの作業フォルダへシンボリックリンクで置いていたことが分かった。Windows ではリンクを作れないので、データファイルを使う部品はシミュレーションできなかった。コピーで置くように直した。部品がそのファイルに書き込んでも、部品のフォルダの元のファイルが変わらなくなる（リンクでは変わっていた）。
- MSYS2 からも入れられるが、手順が長いので案内には書かない。

### 2.6 改行

**推奨: `.gitattributes` を足し、テキストファイルは Windows でも LF のまま取り出す。`.bat` だけは CRLF。**

- Windows の git は、設定によって取り出すときに改行を CRLF に変える。.drawio の比較やシナリオの読み込みが狂わないよう、LF に固定する。
- LogicQuill が保存するファイルは、今もバイト列で書いているので LF のまま。

### 2.7 テストと証拠

**推奨: GitHub Actions に Windows の実行環境（windows-latest）を足し、Python 3.9 と 3.13 でユニットテストを回す。Icarus も入れて回す。**

- シンボリックリンクと chmod のテストは、Windows では理由を書いて飛ばす。リンクの代わりの `logicquill.cmd` には、Windows 用のテストを足す。
- Icarus が無いと失敗する `test_sketch_wire` を、ほかと同じく飛ばすように直す（Windows とは関係ないテストの不備）。
- 全部のテストを 1 回でまとめて回すと、Windows では途中で止まった。1 段目のあとは止まらない（子プロセスの出力を読む所で文字コードの例外が出て、待ち続けていたと見られる）。
- ブラウザのテスト（draw.io での操作）は、まずこの PC の Windows で 1 回手で回す。CI に入れるかは、その結果を見て決める。
- README と使い方に「Windows で試したもの」を書く。試していないものは書かない。

## 3. しないこと

- Windows 用のインストーラー（.exe や .msi）は作らない。
- PowerShell のスクリプトは作らない。
- WSL の扱いは変えない（今までどおり動く）。
- Windows だけの機能は足さない。

## 4. 進める順（案）

1. 文字コード、パスの区切り、テストの不備、`.gitattributes`（2.1、2.2、2.6、2.7 のテストの直し）
2. `install.bat`、`start.bat`、`logicquill.cmd`（2.3、2.4）
3. この PC の Windows に Icarus を入れて、シミュレーションとブラウザで確かめる（2.5）
4. Windows の CI と、使い方の Windows の節

## 5. 1 段目の結果（2026-12-23）

- Linux: ユニットテスト 459 件すべて通過（Icarus が無いと飛ばすもの 1 件）。ブラウザのテストも通過。
- Windows の Python 3.9（Icarus なし、ブラウザのテストなし）: 459 件すべて通過、70 件は飛ばした。飛ばした理由は、Icarus が無い 55、シンボリックリンクを作れない 7、sh で動かす 3、git の取り出しでない 2、Windows では 2 段目で扱う 1、Linux の権限 1、ブラウザのテストの準備が無い 1。
- まだ試していないもの: Windows での起動（2 段目）、Windows の Icarus でのシミュレーション（3 段目）、Windows のブラウザでの操作。

## 6. 2 段目の結果（2026-12-23）

- Linux: ユニットテスト 470 件すべて通過（Windows でだけ回す 4 件と、Icarus が無いと飛ばす 1 件を除く）。ブラウザのテストも通過。
- Windows の Python 3.9（Icarus なし）: すべて通過。`.bat` を実際に動かすテスト 4 件も通った: `install.bat --help`、draw.io が無いときの `start.bat`、`start.bat` でサーバーが応答すること、`logicquill.cmd guide` と `status`。
- まだ試していないもの: `install.bat` で本物の draw.io を取ってくること（55 MB）、Windows のブラウザで draw.io を操作すること、Windows の Icarus（3 段目）、使い方の Windows の節（4 段目）。

## 7. 3 段目の結果（2026-12-24）

- Windows の Python 3.9 と Icarus 12（winget、PATH はテストの中で足した）: ユニットテスト 472 件すべて通過。飛ばしたのは 15 件で、Icarus が理由のものは 0 件。部品のテスト、サンプルのシミュレーション（`uart_tx` など）、ステートマシンの重なりの確かめも、Windows の Icarus で通った。
- Linux: 472 件すべて通過（Windows でだけ回す 4 件と、Icarus が無いと飛ばす 1 件を除く）。ブラウザのテストも通過。
- まだ試していないもの: Windows のブラウザでの操作。ブラウザのテストは、Windows 側に Playwright と Chromium を入れる必要があり、テストのスクリプトも `python3` という名前を決め打ちしている。

## 8. Windows でのブラウザのテスト（2026-12-25）

この PC の Windows に、Playwright と Chromium（`%LOCALAPPDATA%\ms-playwright`）を入れた。Windows の node、Python 3.9、Icarus 12 で、ブラウザのテスト（`tests/browser/undo.test.mjs`）を回した。

- 結果: **262 件すべて通過**（ALL PASSED）。Linux と同じ 262 件で、通った項目の名前も一致した。
- ブラウザのテストの直し: Python を `python3` と決め打ちしていたので、Windows では `python` を使う（環境変数 `PYTHON` でも選べる）。テストが期待するパスも `/` 区切りにした。後片付けは、サーバーが止まるのを待ってから作業フォルダを消す（Windows では、使用中のフォルダは消せない）。
- 本体で見つけて直したこと:
  - AI に伝える部品フォルダ（`status` の `parts`）と、部品の一覧が返すフォルダが、Windows では `\` 区切りのままだった。ファイルのパスと同じく `/` 区切りにした。
  - ファイル名に `a:b` と入力すると、Windows ではドライブ `a:` と読まれ、「絶対パスではありません」と出ていた。Linux と同じく「使えない文字があります」と出すようにした（`\x` も同じ）。どちらも保存はされない。
- まだ試していないもの: 人が Windows の普段のブラウザ（Edge など）で使うこと（テストは Playwright の Chromium）。`install.bat` で本物の draw.io を取ってくること。

## 9. 4 段目の結果（2026-12-27）

- CI: GitHub Actions に Windows のジョブ（windows-latest、Python 3.9 と 3.13）を足した。Icarus は winget と同じ配布元のインストーラー（bleyer.org の Icarus 12）を、winget に載っているチェックサムで確かめてから入れ、Path に足す。Icarus が Path に無いときはジョブを失敗させる（シミュレーションのテストが黙って飛ばされないように）。`.bat` を動かすテストも、ここで毎回回る。
- ブラウザのテストは CI に入れない。Linux の CI にも入れていない（draw.io の 55 MB の取得が要る）ので、同じ扱いにした。Windows では 8 節のとおり手で回した。
- `install.bat` で、本物の draw.io を取ってくることを、この PC の Windows で試した。**Python ではダウンロードできなかった**（`CERTIFICATE_VERIFY_FAILED: unable to get issuer certificate`）。GitHub のダウンロード先（release-assets.githubusercontent.com）の証明書は、ISRG Root X1 につながる。Windows のルート証明書は、Windows が自分のプログラムで初めて要ったときに取ってくるが、Python は Windows がすでに持っているものしか見ない。Windows に付いている `curl.exe` では取れた。
  - 直し: Windows で、証明書を確かめられないという誤りのときだけ、`curl.exe` で取り直す。取ったファイルは、これまでどおりチェックサムで確かめる。ほかの誤り（つながらないなど）と、Windows 以外では、今までどおり止まる。
  - 試したこと: 直したあと、`install.bat` で draw.io 32.8.3 が入り、`start.bat` で LogicQuill と draw.io のページが返った（Windows の curl.exe で取得）。
- 使い方（`docs/usage-ja.md` の「Windows（WSL なし）」）と README に、入れ方と、試したものを書いた。PowerShell では `.\install.bat` と打つ（PowerShell と cmd の両方で `--help` が動くことを試した）。
- `AGENTS.md` に、Windows での呼び方（`py -3 logicquill.py`、`start.bat`）を書いた。AI に実際に Windows で使わせることは、まだ試していない。
- まだ試していないもの: 人が Windows の普段のブラウザ（Edge など）で使うこと。Windows で AI に使わせること。Windows 10。
