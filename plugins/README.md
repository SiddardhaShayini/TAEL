# TAEL Plugins Directory (v6.0 Foundation)

Dynamic plugin execution is **disabled in TAEL v6.0** for stability and security.
This directory defines the standard layout validated by `tael_core.plugins`:

```text
plugins/
└── <plugin-name>/
    ├── manifest.toml      # id, name, version, tael_min_version, entrypoint, capabilities
    ├── permissions.toml   # fs_read, fs_write, tools, ui_panel, network
    └── runtime/           # isolated plugin implementation (enabled in future v6.2+)
```
