## Context Management (Forge)

This workspace uses Forge for intelligent context management. Forge tracks which files are most relevant to the user's current task using a hot/warm/cold classification system.

### How to use Forge tools

Before answering code questions about this workspace:

1. Call the `get_relevant_context` tool to get the most relevant files. This returns:
   - **Hot files**: Full content of files being actively worked on
   - **Warm files**: Key sections of recently referenced files
   - **Cold files**: Brief summaries of rarely touched files

2. When the user shares a stack trace, error log, or debugging output, call `analyze_stacktrace` with the text. This works with Python, JavaScript, Java, C#, C/C++, Go, and Rust stack traces, as well as AWS CloudWatch JSON logs.

3. Use `get_file_summary` for a quick overview of a specific file's relevance, dependencies, and content summary.

4. Use `list_tracked_files` to see all files Forge is tracking and their relevance levels.

### Important guidelines

- Do NOT read all files in the workspace. Rely on Forge's curated context to stay within token limits.
- Hot files are the most important — focus your responses on these.
- If context seems stale or missing, ask the user to interact with the relevant files (open/edit them) so Forge can track them.
