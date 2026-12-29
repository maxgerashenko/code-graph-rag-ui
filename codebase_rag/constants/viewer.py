# The interactive HTML graph viewer `cgr export -o graph.html` writes.

VIEWER_SUFFIX = ".html"
VIEWER_PACKAGE = "codebase_rag.viewer"
VIEWER_TEMPLATE = "graph_view.html"
VIEWER_DEFAULT_TITLE = "Code graph"

# Memgraph's Orb (Apache-2.0), the renderer Memgraph Lab is built on. Pinned
# with a subresource-integrity hash so a changed file on the CDN is refused
# rather than run against the user's graph. To bump: download the npm
# tarball, and hash dist/browser/orb.min.js with
# `openssl dgst -sha384 -binary orb.min.js | openssl base64 -A`.
VIEWER_ORB_VERSION = "1.1.0"
VIEWER_ORB_URL = (
    f"https://unpkg.com/@memgraph/orb@{VIEWER_ORB_VERSION}/dist/browser/orb.min.js"
)
VIEWER_ORB_SRI = (
    "sha384-P2jpPR0PRaYiw2OqRETE4Fo0WQpItZyXSTy88EeFZHB0mXtoDAWt8FcZVEd8dDLM"
)

VIEWER_PLACEHOLDER_TITLE = "__CGR_TITLE__"
VIEWER_PLACEHOLDER_DATA = "__CGR_GRAPH_DATA__"
VIEWER_PLACEHOLDER_ORB_URL = "__CGR_ORB_URL__"
VIEWER_PLACEHOLDER_ORB_SRI = "__CGR_ORB_SRI__"
VIEWER_PLACEHOLDER_APP_HEAD = "__CGR_APP_HEAD__"

# What lets an iPad add the page to its Home Screen and open it full screen.
# Only the served page carries it: the files it names sit beside the page on
# `cgr view`'s server, and a file exported to disk has nothing beside it.
VIEWER_APP_HEAD = (
    '<link rel="manifest" href="manifest.webmanifest">\n'
    '<meta name="mobile-web-app-capable" content="yes">\n'
    '<meta name="apple-mobile-web-app-capable" content="yes">\n'
    '<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">\n'
    '<meta name="apple-mobile-web-app-title" content="Code Graph">\n'
    '<meta name="theme-color" content="#0b1020">\n'
    '<link rel="apple-touch-icon" href="apple-touch-icon.png">\n'
    '<link rel="icon" type="image/png" href="icon-192.png">'
)

# A canvas force layout stays responsive to a few thousand nodes; past that
# the page keeps the most connected ones and says so.
VIEWER_MAX_NODES = 5000
# Docstrings are shown in the side panel, not searched; a cap keeps a large
# export's file size dominated by the graph rather than by prose.
VIEWER_MAX_DOC_CHARS = 600

VIEWER_KEY_ID = "id"
VIEWER_KEY_LABEL = "label"
VIEWER_KEY_NAME = "name"
VIEWER_KEY_QN = "qn"
VIEWER_KEY_PATH = "path"
VIEWER_KEY_START = "start"
VIEWER_KEY_END = "end"
VIEWER_KEY_DOC = "doc"
VIEWER_KEY_SOURCE = "s"
VIEWER_KEY_TARGET = "t"
VIEWER_KEY_KIND = "k"
VIEWER_KEY_TITLE = "title"
VIEWER_KEY_META = "meta"
VIEWER_KEY_EDGES = "edges"
VIEWER_KEY_TRUNCATED = "truncated"
VIEWER_KEY_SHOWN_NODES = "shown_nodes"
VIEWER_KEY_PROJECTS = "projects"
VIEWER_PROJECT_LABEL = "Project"

# The dashboard values: PageRank and call communities over CALLS between
# functions and methods, and the dead-code and duplicate lists.
VIEWER_FUNCTION_LABELS = frozenset({"Function", "Method"})
VIEWER_CALLS = "CALLS"
VIEWER_PAGERANK_DAMPING = 0.85
VIEWER_PAGERANK_MAX_ITERATIONS = 100
VIEWER_PAGERANK_TOLERANCE = 1e-8
# Fixed, so the same graph always gets the same communities and colours.
VIEWER_COMMUNITY_SEED = 42
VIEWER_ROOT_FOLDER = "."
VIEWER_DEFINES_EDGES = frozenset({"DEFINES", "DEFINES_METHOD"})
# File -> class -> method is the deepest DEFINES chain the graph holds.
# Paths that hold tests, kept out of a community's folder label.
VIEWER_TEST_DIRS = frozenset({"tests", "test", "__tests__", "e2e", "spec", "specs"})
VIEWER_TEST_FILE_PREFIX = "test_"
VIEWER_TEST_FILE_MARKERS = (".test.", ".spec.", "_test.")
VIEWER_PATH_OWNER_DEPTH = 4
VIEWER_KEY_PAGERANK = "pr"
VIEWER_KEY_COMMUNITY = "cm"
VIEWER_KEY_DEAD = "dead"
VIEWER_KEY_DUPLICATE = "dup"
VIEWER_KEY_DUPLICATES = "duplicates"
VIEWER_KEY_MEMBERS = "members"
VIEWER_KEY_SIZE = "size"
VIEWER_KEY_FOLDER = "folder"
VIEWER_KEY_FOLDER_SHARE = "folder_pct"
VIEWER_KEY_FUNCTIONS = "functions"
VIEWER_KEY_CALL_EDGES = "call_edges"
VIEWER_KEY_MODULARITY = "modularity"
VIEWER_KEY_COMMUNITIES = "communities"
VIEWER_KEY_INSIGHTS = "insights"
VIEWER_KEY_ISSUES = "issues"
VIEWER_ISSUES_FAILED = "Graph view: issue scan of {project} failed: {error}"

# JSON inside a <script> element ends at the first "</script"; escaping these
# characters keeps any string in the graph (a docstring, a file name) from
# closing the element or opening a comment. U+2028/U+2029 are line breaks to
# older JavaScript parsers.
VIEWER_SCRIPT_ESCAPES = {
    "<": "\\u003c",
    ">": "\\u003e",
    "&": "\\u0026",
    " ": "\\u2028",
    " ": "\\u2029",
}

# `cgr view`: the same page, served over HTTP and rebuilt on every load.
VIEWER_SERVER_DEFAULT_HOST = "127.0.0.1"
VIEWER_SERVER_DEFAULT_PORT = 8765
# `cgr view` draws whole repositories: a graph of a few thousand functions
# plus their files and modules runs past the export's 5,000, and a cut graph
# drops the edges to every node it leaves out.
VIEWER_SERVER_MAX_NODES = 25000
VIEWER_SERVER_LOCALHOST = "localhost"
VIEWER_SERVER_LOOPBACK = frozenset({"127.0.0.1", "::1", "localhost"})
VIEWER_SERVER_PAGE_PATHS = frozenset({"/", "/index.html"})
VIEWER_SERVER_CONTENT_TYPE = "text/html; charset=utf-8"
VIEWER_SERVER_HEADER_CONTENT_TYPE = "Content-Type"
VIEWER_SERVER_HEADER_CONTENT_LENGTH = "Content-Length"
VIEWER_SERVER_HEADER_CACHE_CONTROL = "Cache-Control"
VIEWER_SERVER_NO_STORE = "no-store"
VIEWER_SERVER_URL = "http://{host}:{port}/"
VIEWER_SERVER_IPV6_HOST = "[{host}]"
VIEWER_SERVER_ERROR_PAGE = "<p>{message}</p>"
# The files beside the page, by request path: (file in the viewer package,
# content type).
VIEWER_SERVER_ASSETS = {
    "/manifest.webmanifest": ("manifest.webmanifest", "application/manifest+json"),
    "/apple-touch-icon.png": ("apple-touch-icon.png", "image/png"),
    "/icon-192.png": ("icon-192.png", "image/png"),
    "/icon-512.png": ("icon-512.png", "image/png"),
}
# Addresses meaning "every interface": compared against, never bound here.
VIEWER_SERVER_ANY_HOST = frozenset({"0.0.0.0", "::", ""})  # noqa: S104
# A UDP "connect" sends nothing; it only asks the OS which local address
# would route to this public one, which is the machine's LAN address.
VIEWER_SERVER_ROUTE_PROBE = ("192.0.2.1", 80)
VIEWER_SERVER_MDNS_SUFFIX = ".local"
VIEWER_SERVER_NOT_FOUND = "<p>Not found. The graph view is at /.</p>"
VIEWER_SERVER_RENDER_FAILED = "Could not read the graph: {error}"
