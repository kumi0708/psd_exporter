# psd_exporter

PSDファイルからレイヤーを個別PNG画像として切り出し、Qt向けの `screen.json` を自動生成するツール。

---

## インストール

Python 3.10 以上が必要。

```bash
pip install -r requirements.txt
```

---

## 実行方法

### 基本

```bash
python psd_exporter.py input.psd --out screens --name home
```

`screens/home/` フォルダが作成され、各レイヤーのPNGと `screen.json` が出力される。

### オプション一覧

| オプション | 説明 |
|---|---|
| `input.psd` | 入力PSDファイルのパス |
| `--out DIR` | 出力先ルートフォルダ |
| `--name NAME` | 画面名（サブフォルダ名） |
| `--overwrite` | 既存の出力フォルダを上書きする |
| `--include-hidden` | 非表示レイヤーも出力する |
| `--flatten-groups` | グループを結合画像として1枚のPNGに出力する |

---

## 出力ファイル構成

```
screens/
  home/
    screen.json
    bg.png
    speed_meter.png
    needle_speed.png
    icon_warning.png
```

- 表示状態がONのレイヤーのみ出力される
- グループ内のレイヤーは再帰的にフラット展開される
- 同名レイヤーがある場合は `_001`, `_002` が付与される

---

## screen.json 仕様

```json
{
  "name": "home",
  "canvas": {
    "width": 1920,
    "height": 720
  },
  "layers": [
    {
      "id": "bg",
      "group": null,
      "type": "image",
      "src": "bg.png",
      "x": 0,
      "y": 0,
      "w": 1920,
      "h": 720,
      "visible": true
    },
    {
      "id": "needle_speed",
      "group": "Meter",
      "type": "image",
      "src": "needle_speed.png",
      "x": 310,
      "y": 350,
      "w": 120,
      "h": 20,
      "visible": true
    }
  ]
}
```

### フィールド説明

| フィールド | 説明 |
|---|---|
| `name` | 画面名 (`--name` で指定した値) |
| `canvas.width/height` | PSDキャンバスのサイズ |
| `id` | レイヤー名から生成した識別子 |
| `group` | 所属グループ名。トップレベルは `null` |
| `type` | 現在は常に `"image"` |
| `src` | PNGファイル名 |
| `x`, `y` | PSD上での左上原点座標 |
| `w`, `h` | レイヤーの幅・高さ |
| `visible` | PSD上での表示状態 |

座標系はQt・PSDともに左上原点のため、`x`, `y` はそのまま `QLabel::move()` 等に使用できる。

レイヤーの並び順は**下から上**（Qtで順番に描画すれば上のレイヤーが前面に来る）。

---

## Qt側での利用想定

```cpp
// screen.json を読み込んでQtウィジェットを配置する例
QJsonObject root = loadJson("screens/home/screen.json");
QString screenDir = "screens/home/";

for (const QJsonValue &val : root["layers"].toArray()) {
    QJsonObject layer = val.toObject();
    QLabel *label = new QLabel(parent);
    label->setPixmap(QPixmap(screenDir + layer["src"].toString()));
    label->move(layer["x"].toInt(), layer["y"].toInt());
    label->resize(layer["w"].toInt(), layer["h"].toInt());
    label->setVisible(layer["visible"].toBool());
}
```

`needle_` や `btn_` などのプレフィックスを使って `id` で検索することで、特定レイヤーだけ動的に制御できる。

```cpp
// "needle_speed" レイヤーを回転させる例
QLabel *needle = findLayerById("needle_speed");
QTransform transform;
transform.rotate(angle);
needle->setPixmap(original.transformed(transform));
```

---

## レイヤーID命名規則

| プレフィックス | 用途 |
|---|---|
| `bg_` | 背景 |
| `icon_` | アイコン |
| `btn_` | ボタン |
| `needle_` | 回転する針 |
| `text_` | テキスト差し替え |
| `area_` | 当たり判定・描画領域 |
