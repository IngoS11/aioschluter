#!/usr/bin/env python
from setuptools import find_packages, setup

with open("README.md", encoding="utf-8") as file:
    long_description = file.read()

with open("requirements.txt", encoding="utf-8") as file:
    install_requires = list(val.strip() for val in file.readlines())

setup(
    name="aioschluter",
    version="0.2.0",
    author="Ingo Sauerzapf ",
    description="Async Python wrapper for the Schluter-DITRA-E-WIFI thermostats API.",
    long_description=long_description,
    long_description_content_type="text/markdown",
    include_package_data=True,
    url="https://github.com/IngoS11/aioschluter",
    license="MIT License",
    packages=find_packages(exclude=["tests"]),
    package_data={"aioschluter": ["py.typed"]},
    python_requires=">=3.12",
    install_requires=install_requires,
    classifiers=[
        "Development Status :: 3 - Alpha",
        "License :: OSI Approved :: MIT License",
        "Operating System :: OS Independent",
        "Programming Language :: Python",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.12",
        "Programming Language :: Python :: 3.13",
        "Programming Language :: Python :: 3.14",
        "Programming Language :: Python :: 3 :: Only",
        "Typing :: Typed",
    ],
)
