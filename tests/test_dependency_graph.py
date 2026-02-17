"""Tests for the dependency graph and import parsers."""

import os
import tempfile

from forge.dependencies.graph import DependencyGraph
from forge.dependencies.parsers.javascript_parser import extract_js_imports
from forge.dependencies.parsers.java_parser import extract_java_imports
from forge.dependencies.parsers.python_parser import extract_python_imports


# --- Python import parser tests ---

def test_python_import():
    code = "import os\nimport sys"
    imports = extract_python_imports(code)
    assert "os" in imports
    assert "sys" in imports


def test_python_from_import():
    code = "from os.path import join\nfrom collections import defaultdict"
    imports = extract_python_imports(code)
    assert "os.path" in imports
    assert "collections" in imports


def test_python_relative_import():
    code = "from . import utils\nfrom ..config import settings"
    imports = extract_python_imports(code)
    # Relative imports: module is None for "from . import" and "config" for "from ..config"
    assert "config" in imports


def test_python_syntax_error():
    code = "this is not valid python {"
    imports = extract_python_imports(code)
    assert imports == []


# --- JavaScript import parser tests ---

def test_js_import_from():
    code = "import React from 'react';\nimport { useState } from 'react';"
    imports = extract_js_imports(code)
    assert "react" in imports


def test_js_relative_import():
    code = "import { helper } from './utils';\nimport config from '../config';"
    imports = extract_js_imports(code)
    assert "./utils" in imports
    assert "../config" in imports


def test_js_require():
    code = "const fs = require('fs');\nconst path = require('path');"
    imports = extract_js_imports(code)
    assert "fs" in imports
    assert "path" in imports


def test_js_dynamic_import():
    code = "const module = await import('./lazy-module');"
    imports = extract_js_imports(code)
    assert "./lazy-module" in imports


# --- Java import parser tests ---

def test_java_import():
    code = "import java.util.List;\nimport com.example.MyClass;"
    imports = extract_java_imports(code)
    assert "java.util.List" in imports
    assert "com.example.MyClass" in imports


def test_java_static_import():
    code = "import static org.junit.Assert.assertEquals;"
    imports = extract_java_imports(code)
    assert "org.junit.Assert.assertEquals" in imports


def test_java_wildcard_import():
    code = "import java.util.*;"
    imports = extract_java_imports(code)
    assert "java.util.*" in imports


# --- Dependency graph tests ---

def test_graph_update_and_query():
    with tempfile.TemporaryDirectory() as tmpdir:
        # Create two Python files
        a_path = os.path.join(tmpdir, "a.py")
        b_path = os.path.join(tmpdir, "b.py")
        with open(a_path, "w") as f:
            f.write("x = 1\n")
        with open(b_path, "w") as f:
            f.write("import a\n")

        graph = DependencyGraph(tmpdir)
        graph.update_file(b_path)

        # b imports a
        imports = graph.get_imports(b_path)
        assert a_path in imports

        # a is imported by b
        importers = graph.get_importers(a_path)
        assert b_path in importers


def test_graph_neighborhood():
    with tempfile.TemporaryDirectory() as tmpdir:
        a_path = os.path.join(tmpdir, "a.py")
        b_path = os.path.join(tmpdir, "b.py")
        c_path = os.path.join(tmpdir, "c.py")
        with open(a_path, "w") as f:
            f.write("x = 1\n")
        with open(b_path, "w") as f:
            f.write("import a\n")
        with open(c_path, "w") as f:
            f.write("import b\n")

        graph = DependencyGraph(tmpdir)
        graph.update_file(b_path)
        graph.update_file(c_path)

        # Neighborhood of b at depth=1 should include a and c
        neighbors = graph.get_neighborhood(b_path, depth=1)
        assert a_path in neighbors
        assert c_path in neighbors


def test_graph_edge_removal_on_update():
    with tempfile.TemporaryDirectory() as tmpdir:
        a_path = os.path.join(tmpdir, "a.py")
        b_path = os.path.join(tmpdir, "b.py")
        with open(a_path, "w") as f:
            f.write("x = 1\n")
        with open(b_path, "w") as f:
            f.write("import a\n")

        graph = DependencyGraph(tmpdir)
        graph.update_file(b_path)
        assert a_path in graph.get_imports(b_path)

        # Update b to no longer import a
        graph.update_file(b_path, source_code="y = 2\n")
        assert a_path not in graph.get_imports(b_path)
        assert b_path not in graph.get_importers(a_path)
