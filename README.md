# 欧布融合卡 NFC 资料库

按卡面角色和 UID 查找欧布圆环、黑暗圆环的实体玩具卡读数。每张卡保留独立记录，方便对照同一角色的不同卡片。非官方社区项目。

**[按角色查卡](CATALOG.md)**　·　**[提交一张卡](https://github.com/patrickphxdcz-ux/orb-fusion-cards/issues/new?template=card.yml)**　·　**[查看待验证投稿](data/unverified/)**　·　[补充或纠错](https://github.com/patrickphxdcz-ux/orb-fusion-cards/issues/new?template=correction.yml)

## 社区投稿抽查

[ORB RING 批次 65 份数据](reports/orb-ring-01/index.md) · [四份实测与结论](reports/orb-ring-01/README.md)

贝利亚、哥尔赞和欧布起源均报出对应名称。捷德在 DX 圆环上完成了三组读写，现场听到错误音效，UR 待测。四份均已核对模拟数据，其余 60 份待验证，1 份异常单列。

## 卡片工具

[下载仓库 ZIP](https://github.com/patrickphxdcz-ux/orb-fusion-cards/archive/refs/heads/main.zip) 后解压，打开 `tools` 文件夹。双击 `orb-editor.html` 可离线查看、编辑和导出卡片。Windows 用户配好 Python 和 Proxmark3 客户端后，双击 `PM3-Web.cmd` 可选择 COM 口、模拟卡片并查看通信记录。

**[使用说明与常见问题](tools/README.md)** · [实测固件与客户端版本](tools/README.md#实测固件与客户端版本) · [编辑器源码](tools/orb-editor.html) · [启动器源码](tools/pm3-web/)

## 从哪里看起

[贝利亚样本](data/verified/0419E33AC74E81.json)有 45 页读数。[赛罗样本](data/partial/0417427ACA4E81.json)来自一次通信记录，只保留实际读到的 15 页。页号使用十六进制，每页 4 字节。

| 目录 | 收录条件 | 正式索引 |
| --- | --- | --- |
| [verified](data/verified/) | 维护者已核对，覆盖 `00–2C` 全部 45 页 | 完整列 |
| [partial](data/partial/) | 维护者已核对，只有部分页可用 | 部分列 |
| [unverified](data/unverified/) | 社区投稿，等待核对，包括格式正确的完整读数 | 不计入 |

这里的“核对”指核对采集来源、角色标注、UID 校验字节与所记录的页面。不能据此认定卡片真伪或保证能在某款圆环上触发音效。首批样本来自维护者的手机和 Proxmark3 读数及早期通信记录，覆盖 8 个角色。发行版本没有依据时填“未知”。

## 一张卡如何归档

1. 手机用户可在 **Issues → New issue → 提交玩具卡读数** 填表。也可以按[投稿说明](CONTRIBUTING.md)发起 Pull Request。
2. 每份新投稿先进入公开待验证队列。Issue 由维护者整理后录入 `data/unverified/`。维护者合并投稿 PR 前应确认改动仅新增待验证文件。
3. 维护者比对原始读数和来源，复核后另行移入完整区或部分区。缺失页不补零，重复 UID 按补充材料处理。

**提交前须知**　完整玩具卡 UID 和页面会公开，可能长期保留在 Git 历史、分支或下载副本中。只分享你有权公开的玩具卡读数。请移除设备日志、个人信息和访问凭据。不要上传门禁卡、交通卡、银行卡或其他非玩具卡。

## 数据格式

每个 JSON 文件以 14 位大写十六进制 UID 命名。数据分区由文件所在目录决定，投稿人不能在 JSON 内自行标记已验证。

| 字段 | 含义 |
| --- | --- |
| `name`、`edition` | 卡面角色、可确认的版本或出处 |
| `uid` | 7 字节玩具卡序列号，不包含 BCC |
| `source` | `pm3`、`android`、`trace`（通信记录）或 `other` |
| `issue` | 来源 Issue 编号，没有时为 `null` |
| `pages` | 页号到四字节十六进制读数的映射，仅记录实际读到的页 |
| `after_write` | 明确为写后回读的页号列表。空列表表示没有此标注 |

`pages` 中没有的页表示未知。`00 00 00 00` 表示设备返回了四个零字节。末尾 `2B–2C` 的零值只代表读取结果，不能据此判断实际密码内容。库中不收集密码或 PACK。

## 本地查验

在项目根目录运行 `python cards.py check`，只使用 Python 标准库，不需要读卡器。该命令检查各目录的 UID、BCC、页号、字段、卡头、重复记录及索引一致性。工具不会访问 NFC 设备。

[投稿与复核说明](CONTRIBUTING.md) · [样本索引](CATALOG.md)
