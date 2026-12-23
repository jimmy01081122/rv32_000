# 從 Bash 到兩顆 RV32 的資料流

在專案根目錄執行 `python3 sim/flow/pack.py`，用瀏覽器開啟 `build/soc/flow/rv32-trace.html`。打包只需 Python 3，重播可離線使用。頁面內含[固定紀錄](trace.json)，不會執行任意命令或連線到模擬器。

另見[從 RV32 機器碼到 LCD 像素](pixels/README.md)，可從 S2 首幀的任一像素反查寫入指令。

## 追蹤「你」的第一個位元組

```bash
printf 'A 你\n' | ./pair --chat
```

Linux 主機上的 Bash 把六個 bytes 寫進管線。[模擬器](../../verification/soc/s4/pair.cpp)讀出整行，用 A 選擇發送端，將內文和換行送進按鍵接腳。兩台 [S4 SoC](../../verification/soc/s4/README.md) 從 ROM 啟動，各自跑[裸機程式](../../software/soc/s4/chat.c)。主機的系統呼叫與 RTL 分屬不同時間軸。終端收到整行結果時，模擬器已核對雙方 UART 紀錄。

選擇 E4、BD 或 A0，按方向鍵、播放或直接點選事件。全系統的 20 步依事件排序，箭頭表示觀測先後。第 11 和 14 步各可展開 9 個指令事件，同拍出現的事件共享週期。下表以 E4 為例。

| 週期 | 可核對的行為 |
| ---: | --- |
| 369,560 | A 收到第一個鍵碼。中斷在 369,564 進入，取指未命中在 369,580，下一拍 AXI4 接受 32 bytes 的補行請求 |
| 369,917 | A 讀到 `INPUT.HEAD = 0x900000E4`。之後 `sb` 把 E4 寫入 SRAM 的 `draft[0]` |
| 375,354 | A 配置 ROB 標籤 `0x0F92`，PC `0x800003D4`，指令 `sw x15, 0(x22)` |
| 375,358 | AXI4-Lite 接受位址 `0x40000804` 和資料 `0x000000E4`。下一拍寫入 TX FIFO |
| 375,361 | A 的 store 退休，發送握手也在這一拍完成 |
| 375,362 | B 入列後由隊首起為 `01 00 00 00 03 E4`，前五個 bytes 是序號和長度 |
| 375,743 | B 的 `lw x11, 0(x23)` 在 R 通道取得 `0x800000E4`，最高位表示有效。下一拍回到核心並退休 |
| 375,757 | B 寫入 `RX_ACK` 釋放本機佇列的一格 |
| 379,107 | B 驗證封包後，UART 送出內文的 E4 |
| 383,112 | A 收齊 B 回傳的 16 bytes 確認封包 |
| 385,442 | A 的 UART 送出確認字元 A，距離首鍵 15,882 拍，在 100 MHz 下為 158.82 µs |

週期 0 從 ROM 預載完解除重置起算。上表涵蓋一筆無故障交易，未量測主機互動速度、無線電或顯示延遲。ACK 確認對端協定收件，不保證使用者已讀。

## 從原始事件重建

建置沿用 [S4 工具鏈](../../verification/soc/s4/README.md)，另需 GNU readelf 和對應的 RISC-V nm。本次使用 Verilator 4.038、xPack RISC-V GCC 15.2.0。擷取在允許追蹤子程序的 Linux 上執行，使用 Bash 5.2、strace 6.13 和 Python 3.12。建置與擷取可在共享工作目錄的相容環境分開執行。

```bash
sim/flow/build.sh
sim/flow/capture.sh
python3 sim/flow/extract.py
python3 sim/flow/test_extract.py
cmp sim/flow/trace.json build/soc/flow/trace.json
python3 sim/flow/pack.py build/soc/flow/trace.json
# 選用，需 Playwright Python 與 Chromium
python3 sim/flow/check.py
```

- 以 `3784a6e` 為 S4 起點。建置核對原映像雜湊，另產生可查行號的 ELF，比對完整映像一致。只有指定 `RV32_FLOW_TRACE` 才引入[觀測點](observe.svh)，沿用 S4 雙機測試程式。
- `strace` 限定在示範命令及其子程序。原始主機與 RTL 記錄放在忽略的 `build/soc/flow/`。抽取時核對相異程序、共用管線、方向、內容和長度。紀錄只保留呼叫名稱、描述符、請求與完成長度。不同執行環境的 read 請求大小或 strace 格式可能不同。
- [抽取器](extract.py)按裝置、ROB 標籤與配置區間對齊派發、發射、AGU 和退休，核對機器碼、位址、操作數及 MMIO 回應。依單筆未完成交易對齊 AXI4-Lite 和裝置提交。依握手和出列事件重建 A TX 與 B RX 的邏輯順序，逐次比對硬體計數。另核對雙向傳輸、CRC、UART 及主機收件。
- 這份解析針對固定 UTF-8 字串、序號、編譯結果及單次成功傳送。函式入口取首指令退休週期。原始碼由除錯行號映射，最佳化可能合併多行。跨函式連結依程式語意、資料值和封包位置判定，沒有記錄每個中間相依性或 Linux 核心內部操作。
- 六個反例分別破壞管線識別碼、CRC、退休 PC、WDATA、RDATA 和 FIFO 筆數。瀏覽器檢查涵蓋三個位元組、每個 38 步、六種寬度，以及播放、鍵盤和切換層級。重複擷取所得 JSON 的 SHA-256 為 `3e4fc53f9be9ee5df8b1d73e5d96f32a5483965c9d1711770904ef45d5ba6a22`。
