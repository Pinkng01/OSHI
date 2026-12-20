---
title: Input Validation Cheat Sheet
slug: input-validation
url: https://cheatsheetseries.owasp.org/cheatsheets/Input_Validation_Cheat_Sheet.html
source: https://github.com/OWASP/CheatSheetSeries/blob/e87325e273ef8f1b602b3ad3faddb14d33b8c392/cheatsheets/Input_Validation_Cheat_Sheet.md
topic: validation
accessed: 2026-12-20
license: CC BY-SA 4.0
attribution: OWASP Cheat Sheet Series contributors
changes: Metadata added; prose links, images/HTML and reference sections cleaned; code retained.
---

# Input Validation Cheat Sheet

## Introduction

Input validation checks whether data meets an application's requirements before the application uses it. It reduces the risk of malformed data, invalid business operations, and excessive resource consumption. OWASP's Proactive Control C3 distinguishes validation from the additional defenses needed when using that data:

- Use parameterized queries for SQL and context-aware output encoding to prevent cross-site scripting (XSS).
- Check authorization separately: a valid account identifier does not mean the caller may access that account.

## Input Validation Strategies

Validate both **syntax** (the expected type and format) and **semantics** (whether the value makes sense for the operation). For example, a booking needs valid dates and an end date after its start date. CWE-20 describes these checks, including consistency between related fields.

Define rules for each field:

| Input | Rules to enforce |
| --- | --- |
| Fixed choices | Exact membership in the allowed set, including values submitted from drop-down menus |
| Numbers and dates | Expected type, accepted format, and minimum and maximum values |
| Strings | Length limits and the characters or structure required by the field |
| Objects | Allowed fields, required fields, and rules for missing or null values |
| Arrays | Minimum and maximum item counts and validation of every item, including nested objects |

### Allowlist vs Denylist

Define what the application accepts and reject values outside those rules. Do not try to recognize every malicious string. Blocking apostrophes, for example, rejects legitimate names without making a database query safe. For free-form comments, an allowlist can permit broad Unicode text while limiting its length; it need not restrict users to letters and digits.

## Implementing Input Validation

### Parse Safely, Then Validate

Apply request size limits before buffering or parsing input, and configure parser limits such as maximum nesting depth. JSON explicitly supports implementation limits on size, depth, and numbers. A schema check after parsing cannot protect a parser that has already exhausted resources.

Use a maintained parser for the expected format, handle parsing failures, and validate the resulting values before business processing or storage. Configure parsers for untrusted input; see XML External Entity Prevention and Deserialization. Converting text to an integer only establishes a type: it does not establish an acceptable quantity.

Decode according to the protocol before checking field rules. Validate the representation that will actually be used, and avoid decoding it again downstream; CWE-20 explains how inconsistent decoding can invalidate earlier checks.

### Validate Structured Data

Use your framework's validators or a schema validator to enforce field rules. For JSON, explicitly configure required and additional properties; listing a property alone neither requires it nor rejects unknown fields. Apply schemas to nested objects and use item schemas and array length limits. Keep business checks, such as date ordering, alongside these structural checks.

Reject invalid requests with a clear error; do not continue with partially validated data. Bind only intended input fields to application objects; see Mass Assignment.

### Validating Free-form Unicode Text

Agree on a character encoding across components and reject malformed input. Preserve legitimate punctuation and scripts in names and comments. Where a field requires Unicode normalization for consistent comparison, define and apply the same policy before validation, storage, and comparison. Unicode Standard Annex #15 defines the normalization forms and warns that compatibility normalization can erase meaningful distinctions. Normalization is not sanitization and does not replace output encoding.

### Regular Expressions (Regex)

Use regular expressions for simple, structured fields. Require a match of the entire value, using an API such as Python's `fullmatch` where available. Check the engine's character classes and newline behavior rather than assuming patterns behave identically across languages.

Bound input length before matching, avoid patterns with excessive backtracking, and use a non-backtracking engine or a match timeout where supported. Test valid, invalid, and near-matching values; Microsoft's regex guidance explains why near-matches can cause denial of service. Treat a timeout as validation failure.

### Validating Rich User Content

When accepting user-authored HTML, use a maintained HTML sanitization library. Input validation and regular expressions cannot replace that control.

### File Upload Validation

Treat the submitted filename and content type as untrusted metadata. Validate filenames after protocol decoding; an allowed extension alone does not establish safe content. Follow the File Upload Cheat Sheet for content checks, size limits, storage, and safe serving. If a filename or any other input becomes part of a file system path, follow the Path Traversal Prevention Cheat Sheet.

### Email Address Validation

Use a maintained email validation library compatible with the addresses your mail system supports. Format validation does not prove mailbox access. Follow Email Validation and Verification for comparison policies, ownership verification, and email change workflows.

### Host and Forwarded Headers

The `Host` header (`:authority` in HTTP/2 and HTTP/3) is chosen by the client, and so are `Forwarded` and `X-Forwarded-*` headers unless a proxy you control sets them (RFC 9110: Host and :authority, RFC 7239). An application that uses them to build links, pick a tenant or route a request can be made to put an attacker's domain in the password reset links it sends, poison a cache, or reach an internal virtual host (PortSwigger: HTTP Host header attacks, WSTG: Testing for Host Header Injection).

- Build absolute URLs, such as password reset and email links, from configuration instead of the request (Forgot Password Cheat Sheet).
- Accept only the hostnames the application serves and reject other requests. Most frameworks have a setting for it, such as Django's `ALLOWED_HOSTS`, ASP.NET Core's `AllowedHosts` and Rails' `config.hosts`. Set it explicitly, because Rails does no `Host` checks outside development until `config.hosts` is set and ASP.NET Core's host filtering is disabled by default. Do not use the catch-all `*`, which allows any host.
- Use `Forwarded` and `X-Forwarded-*` values only when they come from your own proxies, and have the proxy at the edge remove any that arrive from clients (Spring: Forwarded headers security considerations).
- Give the reverse proxy or load balancer a default virtual host that does not serve the application. It only receives requests whose `Host` matches no site, so a request that names an internal site still reaches it (nginx: How nginx processes a request).

```python
# Django settings.py
ALLOWED_HOSTS = ["www.example.com"]
```

For host handling in cache keys, see the Web Cache Security Cheat Sheet.

### CRLF in Response Header Values

A value the application copies from the request into a response header, such as the target of a redirect in `Location` or a cookie value in `Set-Cookie`, must not contain carriage return (CR) or line feed (LF). If it does, an attacker can end the header line and add headers of their own or start a second response, which can poison a cache or deliver script to other users (CWE-113, WSTG: Testing for HTTP Splitting/Smuggling). RFC 9110 calls field values with CR, LF or NUL "invalid and dangerous" and requires an HTTP recipient to either reject the message or replace each of those characters with a space before further processing or forwarding. That rule applies to HTTP implementations; an application should reject such values outright, as described below.

- Reject a value that contains CR, LF or NUL instead of stripping the characters, and allow only the format the header expects, for example a path from an allowlist for a redirect (Unvalidated Redirects and Forwards Cheat Sheet).
- Decode a value once, then validate it. A check on the encoded form misses `%0d%0a`, and decoding again after the check brings the characters back (CWE-113).
- Set headers through the framework's header API instead of writing raw header lines. Check that your framework version rejects CR and LF in header values, and do not rely on it where it doesn't.
- Test with an encoded CRLF in each parameter that ends up in a response header.

For CR and LF in log entries, see the Logging Cheat Sheet.

## Common Pitfalls

- **Client-only checks:** Validate on the server even when the browser checks the same fields. Client-side validation is bypassable; use it for immediate feedback.
- **Trusting internal sources:** Validate data from internal APIs, partner feeds, queues, and stored records when it crosses a trust boundary. An internal transport does not establish that a value meets the receiving component's rules (CWE-20).
- **Denylisting or “cleaning” input:** Apply field-specific acceptance rules. Removing suspicious characters can change meaning and still does not provide query parameterization or output encoding.
- **Stopping at parsing or outer fields:** Test rejected ranges, missing fields, invalid nested items, and oversized arrays, not just malformed syntax.
- **Assuming regex or Unicode normalization makes data safe:** Check whole-value matching and resource limits; keep normalization consistent with the field's meaning.
- **Trusting upload metadata:** Use the file upload controls above; checking a filename is not checking the file's contents.
- **Logging rejected input verbatim:** Record the failure and relevant metadata without secrets or full request bodies. Escape any retained untrusted values for the log format to prevent log injection; see Logging: Event collection and Data to exclude.
