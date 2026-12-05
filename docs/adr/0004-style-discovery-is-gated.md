# ADR-0004: Visual style is discovered and confirmed, not assumed

## Context

An agent asked to "make a blog" will default to one aesthetic. If that aesthetic
is not the user's, the site is wrong in a way the user cannot articulate, and the
agent cannot fix from feedback like "it's not right."

## Options considered

1. **Ship a good default and iterate on feedback.** Fast, but the first version
   is usually discarded and the user must speak design vocabulary.
2. **Run an explicit style interview, confirm a written Style Brief, then build.**
   Slower start, far fewer restarts.
3. **Ask the user to supply a design.** Pushes a hard task onto them.

## Decision

Option 2 for new and restyle tasks: ask one focused question at a time, offer
contrasting directions when vocabulary is missing, ask what to *avoid*, and get a
yes/correction on a written Style Brief before the first visual build. When the
user wants speed, ship a labelled *provisional* style and keep it cheap to change.

## Consequences

- The first build costs a short conversation.
- Design tokens live in one file, so "make it warmer" is a one-file edit.
- The Style Brief becomes a record of intent that survives the conversation.
