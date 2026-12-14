# Pi Photo Frame

Raspberry Pi OS 64-bit デスクトップ版（labwc）向けの写真立てです。Raspberry Pi 4 / 5、メモリ2 GB以上を推奨します。初回のインストールにはインターネット接続が必要です。

## セットアップ

1. Raspberry Pi にこのディレクトリをコピーし、デスクトップで使うユーザーの端末から次を実行します。

   ```sh
   cd ~/pi-photo-frame
   ./install.sh
   sudo raspi-config
   ```

2. raspi-config でデスクトップへの自動ログインを有効にし、Screen Blanking（画面消灯）を無効にします。縦置きの場合はデスクトップの画面設定で出力を90度または270度回転します。
3. `sudo reboot` で再起動します。ログイン後に Chromium が全画面で開きます。手動起動は `./start.sh`、終了は Alt+F4 です。

インストール先の絶対パスを起動用スクリプトに記録します。移動後は再度 ./install.sh を実行してください。起動方法は [Raspberry Pi 公式キオスクガイド](https://www.raspberrypi.com/tutorials/how-to-use-a-raspberry-pi-in-kiosk-mode/) を参照しています。

## 旧版からの更新

キーリング作成画面で止まる場合は、Pi のリポジトリで `git pull --ff-only` して再起動してください。再インストールは不要です。専用の Chromium は `--password-store=basic` で起動します。このプロファイルにはパスワードを保存しないでください。通常のブラウザや OS のキーリング設定は変更しません。

## 写真の追加

- iPhone を同じ家庭内ネットワークに接続します。画面のQRコードをカメラで読み取り、Safari で「写真を選んで送信」を押します。複数選択できます。初回は写真が届くと再生が始まります。
- 再生中は画面をタップ、クリック、または Q キーでQRコードを表示します。同じ操作で再生画面に戻ります。Safari でブックマークしておくと次回も使えます。Pi の IP アドレスが変わったら再度読み取ってください。
- JPEG、HEIC/HEIF、PNG、WebP を1枚32 MiB、5200万画素まで受け付けます。送信した写真は向きを補正し、長辺最大4096ピクセルの JPEG に変換して保存します。位置情報などのメタデータは引き継ぎません。原本は iPhone に残してください。
- Pi の `~/Pictures/Frame` 直下に直接コピーした写真も表示します。削除もこのフォルダで行えます。ファイル名順で15秒ごとに繰り返し、送信した写真同士は受信順になります。読めない写真は飛ばします。余白は黒で、画像の端は切りません。
- 間隔や保存先は start.sh の Python 起動行の前に `export FRAME_SECONDS=30` や `export FRAME_DIR="$HOME/Pictures/Album"` を追加して変更できます。

## 運用

転送は TCP 8765 番の暗号化されていない HTTP です。信頼できる家庭内 LAN でのみ使用し、インターネットには公開しないでください。QRコードのURLを知る人は写真を追加できます。写真一覧と画像の取得は本体からのみ可能です。キーを更新するには終了後に `~/.config/pi-photo-frame/key` を移動して再起動します。

接続できない場合は、ゲスト Wi-Fi の端末間通信制限や VPN を確認します。自動起動ログは `~/.cache/pi-photo-frame.log` にあります。自動起動を止めるには `~/.config/labwc/autostart` の pi-photo-frame の行を削除します。

テストはインストール先で `.venv/bin/python -m unittest -v` を実行します。
