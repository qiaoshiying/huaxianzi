# -*- coding: utf-8 -*-
"""打包入口文件。

buildozer / python-for-android 打包安卓时，固定从 main.py 启动。
真正的程序仍然全部在 huaxianzi.py 里（需求要求单文件），
这里只做一行转调，桌面上仍然直接双击 huaxianzi.py 即可。
"""

import huaxianzi

if __name__ == "__main__":
    huaxianzi.main()
