[app]

# 应用基本信息
title = 花仙子
package.name = huaxianzi
package.domain = org.huaxianzi

# 源码就在本目录
source.dir = .
source.include_exts = py,kv,ttf,png,jpg
source.exclude_dirs = bin,.buildozer,__pycache__,预览截图
source.exclude_patterns = *.db,*.log,需求.docx

version = 1.1

# 依赖：KivyMD 必须锁 1.2.0，2.0 是另一套 API，本程序跑不起来
requirements = python3,kivy==2.3.2,kivymd==1.2.0,pillow

# 说明：buildozer / python-for-android 默认以本目录的 main.py 作为入口，
# 仓库里已附带 main.py（只做转调，真正逻辑仍在 huaxianzi.py，保持单文件）
# 界面：竖屏、不强制全屏
orientation = portrait
fullscreen = 0

# 安卓参数：64 位、最低 Android 7
android.archs = arm64-v8a
android.api = 33
android.minapi = 24
android.ndk = 25b
android.accept_sdk_license = True

# 本程序不需要任何敏感权限（无网络、无相册、无定位）
android.permissions =

# 启动图底色（应用主色）
presplash_color = #3C985A

[buildozer]
log_level = 2
warn_on_root = 1
