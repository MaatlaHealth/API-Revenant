"""Verification oracles: what decides whether a result matches the evidence.

This package is independent of what it judges. It must not import
``revenant.transform`` or ``revenant.adapter`` and it never reads an Adapter
Document; an architecture test fails the build if it does. Schema validation
is done by a third-party validator, not by the transformation engine.
"""
