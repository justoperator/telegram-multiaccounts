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


def build_dark_theme() -> ft.Theme:
    """Create the dark theme with violet-tinted surfaces and purple accents."""
    scheme = ft.ColorScheme(
        primary="#D0BCFF",
        on_primary="#381E72",
        primary_container="#4F378B",
        on_primary_container="#EADDFF",
        secondary="#D0BCFF",
        on_secondary="#38204F",
        secondary_container="#503B67",
        on_secondary_container="#EBD9FF",
        tertiary="#EFB8E5",
        on_tertiary="#4B2345",
        tertiary_container="#653B5D",
        on_tertiary_container="#FFD7F0",
        error="#FFB4AB",
        on_error="#690005",
        error_container="#93000A",
        on_error_container="#FFDAD6",
        surface="#14101A",
        on_surface="#EAE0F2",
        on_surface_variant="#D0C2DC",
        outline="#A994C3",
        outline_variant="#554766",
        shadow="#000000",
        scrim="#000000",
        inverse_surface="#EAE0F2",
        on_inverse_surface="#322D38",
        inverse_primary="#6938B5",
        surface_tint="#D0BCFF",
        surface_bright="#3B3344",
        surface_container="#211B28",
        surface_container_high="#2C2435",
        surface_container_highest="#372E40",
        surface_container_low="#1C1723",
        surface_container_lowest="#0F0C14",
        surface_dim="#14101A",
    )
    return _build_theme(scheme)


def _build_theme(scheme: ft.ColorScheme) -> ft.Theme:
    """Apply the shared purple control, input, and outline styling."""
    return ft.Theme(
        color_scheme=scheme,
        color_scheme_seed=ft.Colors.DEEP_PURPLE,
        scaffold_bgcolor=scheme.surface,
        divider_theme=ft.DividerTheme(color=scheme.outline_variant),
        input_decoration_theme=ft.InputDecorationTheme(
            border=ft.OutlineInputBorder(
                side=ft.BorderSide(color=scheme.outline),
            ),
            filled=True,
            fill_color=scheme.surface_container_low,
            hover_color=scheme.primary_container,
            focus_color=scheme.primary,
            icon_color=scheme.primary,
            prefix_icon_color=scheme.primary,
            suffix_icon_color=scheme.primary,
        ),
        navigation_drawer_theme=ft.NavigationDrawerTheme(
            bgcolor=scheme.surface,
            indicator_color=scheme.primary_container,
            icon_theme=ft.IconTheme(color=scheme.primary),
        ),
        outlined_button_theme=ft.OutlinedButtonTheme(
            style=ft.ButtonStyle(
                side=ft.BorderSide(color=scheme.outline),
                color=scheme.primary,
            ),
        ),
        icon_button_theme=ft.IconButtonTheme(
            style=ft.ButtonStyle(
                color=scheme.primary,
                overlay_color=scheme.primary_container,
            ),
        ),
    )
