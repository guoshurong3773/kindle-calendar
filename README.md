# 旧 Kindle Paperwhite 2 变身电子日历看板

把吃灰的 Kindle Paperwhite 2（第 6 代，2013）改造成一块常显的墨水屏日历：
公历日期、星期、农历、节气、节日倒计时、当月日历（节日日期下有小字标注）、实时天气 + 三天预报、备忘清单。
一次充电可用数周，不发光不刺眼，适合放书桌、玄关或床头。

## 文件清单

```
kindle-calendar/
├── dashboard_server.py        ← 电脑端：渲染看板图 + HTTP 服务（Windows 直接跑）
├── todo.txt                   ← 备忘内容（每行一条，改完保存即可，下次刷新自动生效）
├── preview/dashboard.png      ← 横版设计预览图
├── preview/demo_december.png  ← 节日标注效果示例（12月，含"圣诞节"标注）
├── preview/dashboard_kindle.png ← 真机实际显示方向（已旋转）
└── kindle/
    ├── kindle_fetch.sh        ← Kindle 端：单次拉图刷屏（测试用）
    └── kindle_run.sh          ← Kindle 端：常驻循环（正式用）
```

> 版面为**横屏设计**（1024×758），Kindle 需横向摆放（配一个横式支架即可）。
> 真机上如果画面方向不对，打开 `dashboard_server.py` 把 `DISPLAY_ROTATION = 90`
> 改成 `270`（或 `180`）再重启电脑端即可。

## 效果预览

见 `preview/dashboard.png`（758×1024，与 Kindle 屏幕同分辨率）。

---

## 一、电脑端（Windows）

1. **装 Python 3**：去 [python.org](https://www.python.org/downloads/) 下载安装，
   安装时务必勾选 **Add Python to PATH**。

2. **装依赖**（命令行执行）：

   ```
   pip install pillow requests cnlunar
   ```

3. **改配置**：用记事本打开 `dashboard_server.py`，修改顶部配置区：

   | 配置项 | 说明 |
   |---|---|
   | `CITY_NAME / LATITUDE / LONGITUDE` | 你的城市名和经纬度（可在地图软件右键复制坐标） |
   | `PORT` | 服务端口，默认 8899 |
   | `REFRESH_MINUTES` | 图片刷新间隔，默认 30 分钟 |

   想改显示内容，直接编辑 `todo.txt`（UTF-8 编码，每行一条）。

4. **启动**：

   ```
   python dashboard_server.py
   ```

   启动后会打印一行 **Kindle 拉图地址**（形如 `http://192.168.x.x:8899/dashboard.png`），记下来。
   浏览器打开它确认能显示。

5. **放行防火墙**：第一次启动 Windows 会弹防火墙提示，勾选"专用网络"并允许；
   如果没弹窗，手动在"Windows 安全中心 → 防火墙 → 允许应用通过防火墙"里给 Python 放行 8899 端口。

6. **开机自启（可选）**：任务计划程序 → 创建基本任务 → 触发器"登录时" →
   操作"启动程序"，程序填 `pythonw.exe`，参数填 `dashboard_server.py 的完整路径`，
   起始于填项目目录。这样电脑开机后看板服务自动运行，Kindle 自动跟着刷新。

## 二、Kindle 端

### 0. 前置条件：越狱

你的机器是 KPW2 / 固件 5.12.2.2（最终版），支持越狱。
按 [kindlemodding.org](https://kindlemodding.org) 的 Paperwhite 2 页面操作：

1. 越狱（WinterBreak：拷文件 → 重启）
2. 装 Hotfix（防止越狱被升级破坏）
3. 装 **KUAL + MRPI**（应用启动器）
4. 装 **USBNetwork**（WiFi SSH，默认密码请按 wiki 教程修改）

中文教程可参考[书伴：Kindle 越狱](https://bookfere.com/post/311.html)。

### 1. 拷文件

用 USB 连接电脑，在 Kindle 根目录建 `dashboard` 文件夹，把 `kindle/` 下两个脚本拷进去。

### 2. 测试

SSH 进 Kindle（`ssh root@kindle的IP`），执行：

```
sh /mnt/us/dashboard/kindle_fetch.sh
```

屏幕应立刻刷出和预览图一样的看板。如果失败：

- **拉图失败**：检查脚本里 `SERVER` 是否改成了电脑端打印的地址；
  确认 Kindle 和电脑连的是**同一个 WiFi**、电脑防火墙已放行；
- **画面正常但字体发虚**：正常现象（212ppi），不用管。

### 3. 常驻运行

测试通过后，执行：

```
nohup /mnt/us/dashboard/kindle_run.sh >/dev/null 2>&1 &
```

之后 Kindle 会每 30 分钟自动拉图刷屏，其余时间深度休眠（屏幕保持画面，几乎不耗电）。
日志在 `/tmp/dashboard.log`。

建议**插电常驻**，摆在小支架上即可，不用纠结续航。

### 4. 使用维护

- Kindle 重启后需要重新执行第 3 步；
- 想换显示内容：改电脑上的 `todo.txt` / 配置即可，Kindle 端不用动；
- 想临时恢复成正常 Kindle：重启即可回到原生系统，看板脚本不影响任何原有功能；
- 万一越狱后系统异常：长按电源键 40 秒强制重启，越狱和改动均不会损坏设备。

## 三、常见问题

| 问题 | 处理 |
|---|---|
| Kindle 拉不到图 | 先在电脑浏览器确认 `http://电脑IP:8899/dashboard.png` 能开；再确认同一 WiFi；最后检查 Windows 防火墙 |
| 电脑 IP 经常变 | 在路由器里给电脑绑定静态 IP（DHCP 保留地址） |
| 刷新有轻微残影 | `eips -f` 已是全刷模式，正常墨水屏特性，无碍 |
| 想要横屏版面 | 把 Kindle 横放 + 修改 `dashboard_server.py` 渲染部分（画布换 1024×758 并旋转），需要的话我可以帮你改 |
| 固件被误升级 | 装 Hotfix + renameotabin（wiki 有教程）后即可防止 |

## 四、方案 C：纯离线日历版（最省事，零依赖）

不依赖电脑、网络、云服务：提前把**未来一年**的日历图（每天一张）生成好，
拷进 Kindle，设备按当天日期自动显示。没有天气；日历、农历、节日标注、节日倒计时都在。

### 1. 电脑上生成图片包（一次性）

```
python generate_offline.py
```

生成 `offline_images/` 文件夹（366 张图，约 15MB）。

### 2. 拷进 Kindle（USB）

1. USB 连接 Kindle，把 `offline_images/` 整个文件夹拷到 Kindle 根目录的
   `dashboard/` 文件夹里
2. 把 `kindle/kindle_offline.sh` 也拷进去

### 3. 启动

SSH 进 Kindle：

```
sh /mnt/us/dashboard/kindle_offline.sh     # 手动测试一次
nohup /mnt/us/dashboard/kindle_offline.sh >/dev/null 2>&1 &   # 常驻
```

之后每 30 分钟自动按当天日期换图，其余时间深度休眠，一次充电可用很久。

### 4. 离线版的两种玩法

- **纯离线**：什么都不填，就是一块永不断网的日历牌
- **混合模式**（推荐）：编辑 `kindle_offline.sh` 里的 `LAN_URL`，填上局域网版
  地址（如 `http://192.168.1.100:8899/dashboard.png`）——电脑开机时自动显示
  带天气的实时看板，电脑关机时自动回退到离线日历图，两头兼顾

### 5. 图片过期怎么办

一年后图片包用完（画面停留在最后一张），重新在电脑上跑一次
`python generate_offline.py`，替换 Kindle 里的 `offline_images/` 即可。

## 五、方案 B：云端部署（电脑不长开时用这个）

原理：GitHub 的免费 Actions 每 30 分钟在云端渲染一次看板图并提交回仓库，
Kindle 直接通过 jsDelivr CDN（国内一般可直连）拉最新图，家里任何设备都不用开机。

### 1. 准备 GitHub 仓库

1. 注册/登录 [github.com](https://github.com)，新建一个 **公开（Public）** 仓库，
   名字如 `kindle-calendar`（私有仓库 jsDelivr 拿不到图）
2. 把本项目所有文件（含 `.github/workflows/render.yml`）上传到仓库
3. 打开仓库的 **Actions** 标签页 → 选中 render-dashboard → 点 **Enable workflows**
4. 编辑 `.github/workflows/render.yml`，把其中的城市/经纬度改成你的，提交
5. 点 **Run workflow** 手动跑一次验证；跑完后仓库的 `preview/` 里应出现
   `dashboard_kindle.png`，且文件 URL 能在浏览器打开

说明：仓库里只放看板图片和脚本，没有任何隐私信息，公开没有问题。
Actions 定时任务偶尔会延迟几分钟，属正常现象。

### 2. Kindle 端改用云版脚本

拷贝 `kindle/kindle_fetch_cloud.sh` 和 `kindle_run_cloud.sh` 到 Kindle 的
`/mnt/us/dashboard/`，把脚本开头的 `REPO="yourname/kindle-calendar"`
改成你的仓库，然后：

```
sh /mnt/us/dashboard/kindle_fetch_cloud.sh        # 单次测试
nohup /mnt/us/dashboard/kindle_run_cloud.sh >/dev/null 2>&1 &   # 常驻
```

拉图逻辑：先用 GitHub API 取最新提交号拼出带版本号的 jsDelivr 地址（绕过 CDN
缓存），取不到提交号时退回分支地址（画面最多滞后一轮刷新）。

### 3. 两个方案怎么选

- 家里有常开设备（NAS/树莓派/旧手机）→ 用局域网版（更快、零外部依赖）
- 没有常开设备 → 用本云版，彻底摆脱电脑

## 五、后续可扩展

- 接入待办服务（滴答清单/Google Tasks API）
- 显示人生周历、番茄钟、倒计时牌（距离某个纪念日）
- 智能家居状态（Home Assistant）
