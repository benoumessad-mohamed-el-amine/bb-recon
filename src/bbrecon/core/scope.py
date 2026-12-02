"""Scope gate -- the first thing that runs, before any target is touched.

Every bug-bounty program publishes an in-scope list. This gate parses that list
and refuses anything not explicitly in it: out-of-scope hosts, private/internal
ranges, and (optionally) wildcard matches. Nothing in bb-recon is allowed to
probe a target that hasn't passed through here.

This is the piece that keeps the tool on the right side of the line: it can only
act inside permission you've declared.
"""
from __future__ import annotations

import fnmatch
import ipaddress
from dataclasses import dataclass, field
from urllib.parse import urlparse


class OutOfScope(Exception):
    """Raised when a target is not covered by the program scope."""


@dataclass
class Scope:
    # e.g. ["*.example.com", "api.example.com", "203.0.113.0/24"]
    in_scope: list[str] = field(default_factory=list)
    out_of_scope: list[str] = field(default_factory=list)
    # refuse RFC1918 / loopback even if a wildcard would match them
    block_private: bool = True

    @classmethod
    def from_dict(cls, d: dict) -> "Scope":
        return cls(
            in_scope=list(d.get("in_scope", [])),
            out_of_scope=list(d.get("out_of_scope", [])),
            block_private=bool(d.get("block_private", True)),
        )

    def _host_of(self, target: str) -> str:
        if "://" in target:
            return urlparse(target).hostname or ""
        return target.split("/")[0].split(":")[0]

    def _is_private(self, host: str) -> bool:
        try:
            ip = ipaddress.ip_address(host)
        except ValueError:
            return host in ("localhost",)
        # Check concrete categories, not ip.is_private: Python 3.12+ folded the
        # documentation ranges (e.g. 203.0.113.0/24) into is_private, which would
        # wrongly reject perfectly valid in-scope test targets.
        return ip.is_loopback or ip.is_link_local or ip.is_unspecified or any(
            ip in net for net in (
                ipaddress.ip_network("10.0.0.0/8"),
                ipaddress.ip_network("172.16.0.0/12"),
                ipaddress.ip_network("192.168.0.0/16"),
                ipaddress.ip_network("fc00::/7"),
            )
        )

    def _matches(self, host: str, patterns: list[str]) -> bool:
        for p in patterns:
            # CIDR match for IP targets
            if "/" in p:
                try:
                    if ipaddress.ip_address(host) in ipaddress.ip_network(p, strict=False):
                        return True
                    continue
                except ValueError:
                    pass
            if fnmatch.fnmatch(host, p):
                return True
        return False

    def check(self, target: str) -> str:
        """Return the normalized host if in scope, else raise OutOfScope."""
        host = self._host_of(target).lower().strip()
        if not host:
            raise OutOfScope(f"cannot parse a host from {target!r}")
        if self.block_private and self._is_private(host):
            raise OutOfScope(f"{host} is a private/loopback address")
        if self._matches(host, self.out_of_scope):
            raise OutOfScope(f"{host} is explicitly out of scope")
        if not self._matches(host, self.in_scope):
            raise OutOfScope(f"{host} is not in the in-scope list")
        return host

    def allows(self, target: str) -> bool:
        try:
            self.check(target)
            return True
        except OutOfScope:
            return False
