"""Purple light and dark application themes."""

import flet as ft


def build_light_theme() -> ft.Theme:
    """Create the white theme with purple controls, outlines, and surfaces."""
    scheme = ft.ColorScheme(
        primary="#6938B5",
        on_primary="#FFFFFF",
        primary_container="#EBDDFF",
        on_primary_container="#25005A",
        secondary="#73548C",
        on_secondary="#FFFFFF",
        secondary_container="#F0DBFF",
        on_secondary_container="#28123F",
        tertiary="#8A4F7D",
        on_tertiary="#FFFFFF",
        tertiary_container="#FFD7F0",
        on_tertiary_container="#37102E",
        error="#BA1A1A",
        on_error="#FFFFFF",
        error_container="#FFDAD6",
        on_error_container="#410002",
        surface="#FFFBFF",
        on_surface="#1D1925",
        on_surface_variant="#51465E",
        outline="#79688B",
        outline_variant="#D6C8E2",
        shadow="#000000",
        scrim="#000000",
        inverse_surface="#322D38",
        on_inverse_surface="#F5EFFA",
        inverse_primary="#D6BCFF",
        surface_tint="#6938B5",
        surface_bright="#FFFBFF",
        surface_container="#F8F2FC",
        surface_container_high="#F2ECF7",
        surface_container_highest="#ECE6F2",
        surface_container_low="#FCF7FF",
        surface_container_lowest="#FFFFFF",
        surface_dim="#DED8E4",
    )
    return _build_theme(scheme)
# WIP: initial draft implementation
