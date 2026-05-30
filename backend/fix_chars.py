#!/usr/bin/env python3
import ast
data = open("app.py").read()
data = data.replace("\uff08","(").replace("\uff09",")").replace("\uff0c",",")
open("app.py","w").write(data)
ast.parse(open("app.py").read())
print("Syntax OK")
