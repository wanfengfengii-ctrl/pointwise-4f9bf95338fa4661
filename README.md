# 松柏共绘墙

老师用同一份墙形和色卡组织学员绘稿。甲台负责初稿，乙台按正式停办材料接班，印样员按号领取整墙定稿。样例 `mural` 的 A 与 B、B 与 C 共享边，A 与 C 对角相接。

## 运行

使用 Python 3.11 标准库。在项目目录执行完整正常回归和本机演示。

```sh
python3 -B check_project.py
python3 -B -m tests.http_fixture
```

演示创建临时工作目录与两个仅监听回环地址的 HTTP 工作台，使用实际网页表单保存色样及转发正式材料，输出试色、待齐、接手和读回结果。

手动使用时先运行 `mktemp -d` 取得临时目录。在两个终端将 `<临时目录>` 换成同一个实际目录。

```sh
python3 -B -m desk.http_app --desk jia --data-dir '<临时目录>'
python3 -B -m desk.http_app --desk yi --data-dir '<临时目录>'
```

甲台默认监听 `127.0.0.1:8761`，乙台默认监听 `127.0.0.1:8762`。访问各自的 `/walls/mural`。`--port` 可指定其他端口，`--sample` 可指定项目内另一份样例配置。目录保存 `jia.sqlite3`、`yi.sqlite3` 和 `proofs.sqlite3`。同一配置重开沿用已存事实，矛盾配置拒绝启用。两台的工作台会话分别保存在浏览器 Cookie 中。

## 一轮绘稿

1. 打开甲台墙页，确认 A、B、C 及墙形空位。
2. 在 A 以 `black=1`、`micro=1` 试色。结果为 `(1,2,3)`，B 未绘。各通道以 `(2S+W)//(2W)` 计算，邻接差为两个 RGB 通道和的绝对差。
3. 从甲台墙页正式保存 A；给 B 保存 `blue=1`，给 C 保存 `black=1`。墙页展示正式稿及本台编辑历史。
4. 登记 `morning`，选格填 `A,B`。办理格填 A 并领取正式原件。乙台的接收表单填写 `morning`，粘贴完整材料并提交。
5. 乙台交班页显示待齐。甲台仍可编辑 B 与 C。可先查看 B 的选格预览，再保存一笔同色 B，最后停办 B 并领取正式材料。正式稿和预览可同色，编辑出处用来区分两笔。停办后的旧表单拒绝写入。
6. 在乙台交入 B 的正式材料，整单开放 A、B。乙台可继续编辑，原材料重投返回原回执并保留新编辑。未移交的 C 继续归甲台。
7. 覆盖完整且交班齐备时，从墙页封存定稿。未绘和待齐给出缺项。A、B、C 为 `(1,2,3)`、`(0,0,180)`、`(0,0,0)` 时，两条共享边的通道和差为 174 和 180。
8. 按定稿链接领取固定校样。后续编辑可生成另一份新定稿，原号沿用原色样、格序和出处。

## HTTP 接口

浏览器使用 HTML 与 URL 编码表单。程序调用可发送 `Accept: application/json`，JSON 请求使用 `Content-Type: application/json`。墙号、格号和交班号使用字母或数字开头，后续可用字母、数字、短横线和下划线，最多 64 个字符。

| 方法与路径 | 输入与结果 |
| --- | --- |
| `GET /walls/{wall}` | 墙格、实际起稿与本台历史。网页按权限发放编辑表单。JSON 返回 `order` 及 `cells`。 |
| `POST /preview` | `wall`、`cell`、`recipe`。`recipe` 如 `{"black":1,"micro":1}`，网页按 `part.色名` 提交。返回 `rgb` 和边邻 `difference`，未绘的差值为 `null`。 |
| `POST /edits` | 与试色相同的墙格及配方，加上该页的 `token` 和同一会话 Cookie。返回 201，带本次 `origin`、`parent`、`rgb` 及配方。 |
| `POST /handoffs` | 甲台登记使用 `{"action":"declare","order":"morning","wall":"mural","target":"yi","cells":["A","B"]}`。逐格查看或停办使用同一入口，传 `action` 为 `preview` 或 `stop`，以及 `order`、`wall`、`cell`。重复停办操作领取原材料。 |
| `POST /handoff-intake` | 乙台接收原材料 JSON 正文，或以 `order` 和 `material` 提交对应办理号及原材料原文。返回 `pending` 或 `taken_over`、已收和缺格，以及齐备时的唯一回执。 |
| `GET /handoffs/{id}` | 从乙台查看待齐进度或接手进度、固定底稿和当前工作区。 |
| `POST /proofs` | 提交 `wall`，成功返回 201 及 `number`、有序格稿和共享边结果。 |
| `GET /proofs/{id}` | 读取原号固定校样。 |
| `POST /resample-rounds` | 从定稿页开复样轮，提交 `proof`、`cups`、`stock`，见 RESAMPLE.md。 |
| `GET /resample-rounds/{round}` | 读取复样轮的办理口径、共料余量、两杯许可与实调。 |
| `POST /resample-rounds/{round}/mixes` | 本台提交一杯实调。 |
| `POST /resamples`、`GET /resamples/{number}` | 两杯齐备后签出并原号领取复样。 |

出件由现场人员转交，收件使用固定范围、材料类型、底稿出处与已有实收核验相容性。选格预览沿用同一外层并标为 `preview`。正式停办件标为 `cutoff`，未绘格的 `base` 为 `null`。配置固定甲台向乙台交班，同一格同时只属于一张选格单。

未知墙、未知或不可绘格、未知交班及定稿号返回 404。格式损坏的 HTTP 正文返回 400，非法配方、表单绑定及材料字段返回 422。当前不可编辑、交班冲突或定稿待完成返回 409。定稿待完成返回 `review.missing`、`review.pending`。短暂存储争用返回 503，可通过原入口重试。
