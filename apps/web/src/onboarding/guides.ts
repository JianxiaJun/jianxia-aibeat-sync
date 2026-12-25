export type GuideId = 'beat' | 'templates' | 'scenes' | 'vocal' | 'tools' | 'reframe' | 'assets' | 'library' | 'history'
export type GuideStatus = 'new' | 'skipped' | 'completed'
export interface GuideStep { target: string; title: string; text: string }
export interface GuideDefinition { id: GuideId; label: string; desc: string; group: 'create' | 'manage'; icon: string; steps: GuideStep[] }
export const GUIDE_PROGRESS_KEY = 'jianxia.guides.v1'
export const guides: GuideDefinition[] = [
  { id:'beat', label:'卡点创作', desc:'画面类型、卡点模式、素材、音乐节拍、画幅、转场调色与生成', group:'create', icon:'sparkles', steps:[
    {target:'[data-tour="media-mode"]',title:'① 画面类型：决定用什么素材',text:'图片卡点适合相册、写真和静态封面；视频卡点适合已经剪好的片段；混合卡点会把图片和视频一起编排进同一条成片。先选类型，后面的素材入口和成片方式会随之变化。'},
    {target:'[data-guide="beat-rhythm"]',title:'② 卡点模式：决定画面怎么切',text:'点击下拉可以在5档预设间选择。不同模式会改变镜头切换密度、切点分布和转场时长：想稳妥出片先用经典智能，高能快剪可选极速脉冲，想要柔和留白可选慢摇氛围。'},
    {target:'[data-guide="beat-source"]',title:'③ 素材来源：导入图片或视频',text:'这里显示当前已选素材和数量。可以“选文件”或“选目录”导入；右上角“随机／文件名”决定画面顺序。文件名顺序适合叙事，随机更适合高能卡点。素材未准备好时，卡片会提示还需导入。'},
    {target:'[data-guide="beat-music"]',title:'④ 音乐与节拍：成片的节奏基础',text:'从我的素材选歌、上传本地音频或读取音乐目录，可点“试听”确认曲目。“智能节拍／强鼓点”决定分析方式；“节拍偏移”微调切点早晚，正值向后、负值向前，默认0即可，画面切换会跟随实际鼓点。'},
    {target:'[data-guide="beat-aspect"]',title:'⑤ 画面规格：决定成片画幅',text:'竖屏9:16适合短视频，横屏16:9适合长视频与演示，方形1:1适合信息流。选中后会改变最终输出分辨率与取景裁切方式；底部会同步显示当前比例和帧率。'},
    {target:'[data-guide="beat-transition"]',title:'⑥ 转场：决定镜头如何衔接',text:'硬切干净利落，随机会在每次切换时变化，淡化、溶解、推近等更柔和；“更多”中还有扩展转场。下方“转场时长”控制过渡占据的时间，越长越柔，越短越接近硬切。'},
    {target:'[data-guide="beat-lut"]',title:'⑦ 调色：统一成片色彩风格',text:'这里提供多种3D LUT调色预设，只改变整体色彩和明暗气质，不改变镜头顺序和节奏。默认电影青橙较通用；想要自然可选原片直出，也可以按素材主题选择胶片、冷色或高对比风格。'},
    {target:'[data-guide="beat-fx"]',title:'⑧ 动态光效：让成片有呼吸感',text:'关闭时不增加光效处理；开启后会在最终MP4中真实烧录柔光、氛围光或扫光等效果。强度控制效果明显程度，方向只在扫光类效果中生效；光效会增加一些渲染时间，建议先轻量使用。'},
    {target:'#jxGenerateBtn',title:'⑨ 生成成片：开始分析与渲染',text:'所有素材齐备后点击「生成并加入队列」。程序会依次分析音乐节拍、编排素材、应用画幅／转场／LUT／光效并真实渲染。按钮会显示当前状态，阶段和进度出现在底部；右侧文件夹按钮可打开成片输出目录。'},
  ]},
  { id:'templates', label:'模板卡点', desc:'模板库、素材池、时间线、槽位与属性检查器', group:'create', icon:'stack', steps:[
    {target:'.jx-template-library',title:'模板库',text:'这里可以保存自己的模板、复制重命名、导入导出 JSON，也可以导入成品视频拆成可编辑槽位。'},
    {target:'[data-guide="tpl-assets"]',title:'素材池与填充策略',text:'点素材加入或移出素材池；当前选中槽位后点填入。顺序、随机和是否重复由填充策略决定。'},
    {target:'.tpl-timeline',title:'可编辑槽位时间线',text:'每段代表一个槽位，点击可选中；拖动边界可以同时调整相邻两槽的帧数。'},
    {target:'.tpl-slot-grid',title:'紧凑槽位卡片',text:'卡片只负责浏览和选择，显示缩略图、时长、素材名以及锁定、运动、转场状态，不在这里堆小按钮。'},
    {target:'.tpl-inspector',title:'右侧属性检查器',text:'选中单个槽位后，在这里调整起始帧、时长、镜头运动、缓动与入转场。按钮和输入框都放大了，更不容易误点。'},
    {target:'.tpl-slot-grid',title:'多选槽位后批量编辑',text:'后续操作时，按住 Ctrl 或 ⌘ 点击多个槽位卡片，右侧会从单槽检查器切换为批量面板，可以统一锁定、应用运动或转场。'},
    {target:'.jx-template-panel > .jx-module-primary',title:'保存与生成',text:'确认时间线与素材绑定后，点击「生成模板并加入队列」；完成的模板可保存后下次继续使用。'},
  ]},
  { id:'scenes', label:'镜头分割', desc:'批量勾选、阈值、最短帧与精确重编码', group:'create', icon:'film', steps:[
    {target:'.jx-scene-workspace .jx-asset-list, [data-module="scenes"] .jx-asset-list',title:'勾选待分割的视频',text:'一次最多处理 12 个视频。蓝色勾选表示会被分割，列表会自动占用剩余高度，方便一次看到更多素材。'},
    {target:'[data-guide="scene-threshold"]',title:'检测阈值',text:'阈值越低越敏感，检出镜头越多；越高越保守，越不容易被灯光和快速运动误切。默认 27，常用范围约 22～35。'},
    {target:'[data-guide="scene-min-frames"]',title:'最小场景长度',text:'限制镜头至少有多少帧。数值越大，短碎片越少，但可能漏掉快切；数值越小，检出更多但可能更碎。'},
    {target:'[data-guide="scene-reencode"]',title:'精确重编码模式',text:'开启后按检测边界重新编码，切点更准，适合后续精剪；关闭则直接复制流，速度快但切点受关键帧限制。'},
    {target:'[data-guide="scene-start"]',title:'开始分割',text:'确认参数后点击「分割并加入队列」。右侧会按源视频分组展示每个独立 MP4，可以播放和下载。'},
  ]},
  { id:'vocal', label:'人声分离', desc:'选择音乐、波形试听、切片与导出格式', group:'create', icon:'mic', steps:[
    {target:'[data-guide="vocal-source"]',title:'选择待分离音乐',text:'可从我的素材选择、上传本地音频，或从目录临时读取。支持 MP3、WAV、M4A、FLAC 等格式。'},
    {target:'[data-guide="vocal-waveform"]',title:'真实波形与试听',text:'选中音乐后显示真实解码波形，可以直接播放试听并拖动进度，确认准备处理的是正确音频。'},
    {target:'[data-guide="vocal-split"]',title:'切片时长',text:'输入 0 表示整首输出；大于 0 会同时输出整轨和按秒数切片的人声、伴奏片段。'},
    {target:'[data-guide="vocal-format"]',title:'输出格式与 MP3 码率',text:'WAV 为无损 PCM，兼容性最好；FLAC 无损压缩体积更小；MP3 适合分享，可选 128、192、320 kbps。所有轨与切片统一使用该格式。'},
    {target:'[data-guide="vocal-start"]',title:'开始分离',text:'点击「开始分离并加入队列」。Demucs 会在本机生成人声 Vocals 与伴奏 No Vocals，完成后可分别试听和下载。'},
  ]},
  { id:'tools', label:'音频工具箱', desc:'选择音频、处理模式、参数与导出', group:'create', icon:'sliders', steps:[
    {target:'.jx-app[data-module="tools"] .jx-pick-row',title:'选择输入音频',text:'从我的素材选择已有音频，或上传新的音乐与录音。选中的文件会作为所有处理模式的输入。'},
    {target:'.jx-app[data-module="tools"] .jx-mode-grid',title:'选择处理模式',text:'裁剪、淡入淡出、音量、变速、降噪、混响、智能分割与格式转换等模式在这里切换，每张卡片代表一种处理。'},
    {target:'.jx-app[data-module="tools"] .jx-tool-panel > .jx-tool-block:nth-of-type(3)',title:'调整当前模式参数',text:'参数区会随模式变化：例如裁剪的时间、淡入淡出的秒数、音量分贝或变调倍数。'},
    {target:'.jx-app[data-module="tools"] .jx-module-primary',title:'开始处理并查看结果',text:'点击「处理并加入队列」后由 FFmpeg 在本机处理，右侧会列出真实输出文件，可下载或打开所在位置。'},
  ]},
  { id:'reframe', label:'画幅重构', desc:'源视频选择器、目标画幅、布局与取景', group:'create', icon:'crop', steps:[
    {target:'.rf-source-block',title:'当前源视频',text:'这里只显示当前选中的视频，点击更换会打开大选择器。确认后才切换源视频，避免误触重置取景。'},
    {target:'.rf-preset-grid',title:'目标画幅',text:'选择竖屏、横屏、方形、宽银幕等预设，也可以自定义宽高。目标画幅决定最终成片尺寸。'},
    {target:'.rf-layout-grid',title:'适配方式',text:'模糊背景保留完整画面并延展背景；留边、三联、框选裁切和三片分屏适合不同用法。'},
    {target:'[data-guide="reframe-layout-params"]',title:'当前布局的专属参数',text:'使用模糊背景时，重点看下方三个滑块：模糊强度越高背景越虚，过高会丢失背景细节；背景压暗0为不压暗，越高背景越暗、主体越突出；背景饱和100为原色，降低可减少背景杂色，过高会更抢眼。其它布局这里会换成底色、分栏间隔或裁剪参数。'},
    {target:'[data-guide="reframe-start"]',title:'开始重构并加入队列',text:'确认预览后点击「开始重构并加入队列」。重构会保留原音频，输出登记为可继续送入卡点创作或镜头分割的素材。'},
  ]},
  { id:'assets', label:'我的素材', desc:'导入、筛选排序、批量选择与预览', group:'manage', icon:'image', steps:[
    {target:'.jx-assets-toolbar',title:'搜索、筛选与视图',text:'按名称搜索，按全部、音乐、视频、图片筛选，并在网格和列表之间切换。'},
    {target:'.jx-assets-bulkbar',title:'批量勾选',text:'勾选素材后可全选当前结果、反选或清空，再统一填充到创作模式。拖动文件到页面也可以导入。'},
    {target:'.jx-assets-grid',title:'素材列表',text:'点击卡片选择或取消；点击预览查看图片与视频。封面来自真实缓存缩略图，不把源视频当封面反复加载。'},
    {target:'.jx-assets-action',title:'填充到创作模式',text:'选择目标模式后，把已选的音乐、图片或视频带入对应工作区，不需要重复上传。'},
  ]},
  { id:'library', label:'素材目录', desc:'默认素材库、外部只读目录与自动检测', group:'manage', icon:'folder', steps:[
    {target:'.jx-dirs-list',title:'目录列表',text:'默认素材库由软件管理分类；外部目录通过只读识别加入，不会移动或修改原文件。'},
    {target:'.jx-dirs-detail',title:'目录配置与统计',text:'这里显示真实路径、分类文件夹和扫描数量。默认素材库可修改位置，但不会自动搬动已有文件。'},
    {target:'.jx-dirs-add',title:'添加外部识别目录',text:'输入或选择自己的素材文件夹，可设置名称、是否启用以及是否递归扫描子目录。'},
    {target:'.jx-dirs-switch',title:'自动检测目录变化',text:'开启后，外部程序直接复制、移动或改名文件也会被识别。识别目录始终只读，删除配置不等于删除文件。'},
  ]},
  { id:'history', label:'历史记录', desc:'筛选、成片预览、小窗播放与记录管理', group:'manage', icon:'clock', steps:[
    {target:'.jx-history-toolbar',title:'历史工具栏',text:'这里可以切换视图、进入批量管理或查看任务状态。新的任务完成后会写入本地记录。'},
    {target:'.jx-history-filters',title:'按类型筛选',text:'按卡点成片、模板、人声、镜头、画幅等类型筛选，只显示你需要回看的任务。'},
    {target:'.jx-history-panel',title:'任务卡片',text:'卡片显示类型、状态和结果摘要。只有带真实成片地址的任务才提供预览；成片按日期目录保存在本地。'},
    {target:'.jx-history-preview-actions, .jx-history-panel',title:'预览与小窗',text:'点击可预览成片。弹窗底部的小窗口播放会打开独立悬浮窗，最小化主窗口后仍然保留；删除记录不会删除成片文件。'},
  ]},
]
export function guideById(id: GuideId): GuideDefinition { return guides.find(g => g.id === id)! }
export function readGuideProgress(): Partial<Record<GuideId, GuideStatus>> { try { return JSON.parse(localStorage.getItem(GUIDE_PROGRESS_KEY) || '{}') } catch { return {} } }
export function writeGuideStatus(id: GuideId, status: GuideStatus) { const data = readGuideProgress(); data[id] = status; try { localStorage.setItem(GUIDE_PROGRESS_KEY, JSON.stringify(data)) } catch { /* optional */ } }
export function resetGuideProgress() { try { localStorage.removeItem(GUIDE_PROGRESS_KEY) } catch { /* optional */ } }
