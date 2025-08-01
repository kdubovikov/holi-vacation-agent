"""Playwright-based parser for Holidu website automation."""

import asyncio
import re
from typing import List, Optional, Dict, Any
from playwright.async_api import async_playwright, Browser, Page, TimeoutError

from .models import Property, SearchResult, SearchParams
from .selectors import HoliduSelectors


class HoliduParser:
    """Playwright-based parser for automating Holidu vacation rental search."""

    def __init__(
        self, headless: bool = True, timeout: int = 30000, debug: bool = False
    ):
        """Initialize the parser.

        Args:
            headless: Whether to run browser in headless mode
            timeout: Default timeout for operations in milliseconds
            debug: Whether to enable debug mode with screenshots
        """
        self.headless = headless
        self.timeout = timeout
        self.debug = debug
        self.browser: Optional[Browser] = None
        self.page: Optional[Page] = None
        self.selectors = HoliduSelectors()

    async def __aenter__(self):
        """Async context manager entry."""
        await self.start()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit."""
        await self.close()

    async def start(self) -> None:
        """Start the browser and create a new page."""
        playwright = await async_playwright().start()
        self.browser = await playwright.chromium.launch(headless=self.headless)

        # Create a new incognito context to avoid cache, cookies, storage reuse
        self.context = await self.browser.new_context(
            viewport={"width": 1920, "height": 1080},
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36",
            locale="en-US",
        )

        self.page = await self.context.new_page()

        # Set viewport and user agent
        await self.page.set_viewport_size({"width": 1920, "height": 1080})
        await self.page.set_extra_http_headers({"Accept-Language": "en-US,en;q=0.9"})

    async def close(self) -> None:
        """Close the browser."""
        if self.browser:
            await self.browser.close()

    async def navigate_to_holidu(self) -> None:
        """Navigate to Holidu homepage."""
        if not self.page:
            raise RuntimeError("Browser not started. Call start() first.")

        await self.page.goto(
            "https://www.holidu.ca/?authAuto=1", wait_until="domcontentloaded"
        )

        # Handle cookie banner first
        try:
            await self.page.click(self.selectors.COOKIE_ACCEPT, timeout=5000)
            print("DEBUG: Accepted cookies")
        except TimeoutError:
            print("DEBUG: No cookie banner found")

        # Wait for the search form to be visible
        await self.page.wait_for_selector(
            self.selectors.DESTINATION_INPUT, timeout=self.timeout
        )

    async def search_properties(self, params: SearchParams) -> SearchResult:
        """Search for properties by constructing URL directly.

        Args:
            params: Search parameters

        Returns:
            SearchResult containing found properties
        """
        try:
            # Construct search URL directly - much more reliable!
            search_url = self._build_search_url(params)
            print(f"DEBUG: Navigating directly to search URL: {search_url}")

            await self.start()
            await self.page.goto(search_url, wait_until="domcontentloaded")
            await self._debug_screenshot("01_search_results_page")

            # Wait for search results to load
            print("DEBUG: Waiting for search results to load...")
            await asyncio.sleep(7)
            await self._debug_screenshot("02_results_loaded")

            # Parse properties
            properties = await self._parse_properties()
            print(f"DEBUG: Found {len(properties)} properties")

            return SearchResult(
                properties=properties,
                total_results=len(properties),
                search_params=params,
                success=True,
            )

        except Exception as e:
            print(f"DEBUG: Error occurred: {e}")
            await self._debug_screenshot("error_state")
            return SearchResult(
                properties=[],
                total_results=0,
                search_params=params,
                success=False,
                error_message=str(e),
            )

    def _build_search_url(self, params: SearchParams) -> str:
        """Build search URL from parameters."""
        from urllib.parse import quote
        from datetime import datetime, timedelta

        # Format destination for URL (replace spaces with dashes, etc.)
        destination_formatted = params.destination.replace(" ", "--").replace(",", "--")

        # Format dates (use provided datetime objects or defaults)
        if params.checkin_date:
            checkin_date = params.checkin_date.strftime("%Y-%m-%d")
        else:
            # Default to next month if no date provided
            default_checkin = datetime.now() + timedelta(days=30)
            checkin_date = default_checkin.strftime("%Y-%m-%d")

        if params.checkout_date:
            checkout_date = params.checkout_date.strftime("%Y-%m-%d")
        else:
            # Default to 7 days after checkin
            if params.checkin_date:
                default_checkout = params.checkin_date + timedelta(days=7)
            else:
                default_checkout = datetime.now() + timedelta(days=37)
            checkout_date = default_checkout.strftime("%Y-%m-%d")

        # Build URL
        base_url = "https://www.holidu.ca/s"
        url = f"{base_url}/{quote(destination_formatted)}?checkin={checkin_date}&checkout={checkout_date}&adults={params.guests}&children=0"

        return url

    async def _set_dates(self, checkin: str, checkout: str) -> None:
        """Set check-in and check-out dates based on recorder test."""
        print(f"DEBUG: Setting dates - checkin: {checkin}, checkout: {checkout}")

        # Based on your recorded test, dates are selected by button text like '10/08/', '23/08/'
        # For August 2025: format like '10/08/' for day 10

        try:
            # Based on your recorded test: await page.getByRole('button', { name: '10/08/' }).click();
            checkin_button_text = f"{checkin}/08/"
            checkout_button_text = f"{checkout}/08/"

            print(f"DEBUG: Looking for checkin button with text: {checkin_button_text}")
            await self.page.get_by_role("button", name=checkin_button_text).click(
                timeout=5000
            )
            print("DEBUG: Clicked check-in date")

            print(
                f"DEBUG: Looking for checkout button with text: {checkout_button_text}"
            )
            await self.page.get_by_role("button", name=checkout_button_text).click(
                timeout=5000
            )
            print("DEBUG: Clicked check-out date")

            # Click Apply button to confirm date selection and trigger guest popup
            await asyncio.sleep(0.5)
            await self.page.click("button:has-text('Apply')", timeout=5000)
            print("DEBUG: Clicked Apply button for dates")

        except Exception as e:
            print(f"DEBUG: Date selection failed: {e}")
            # Try alternative approach - look for any date buttons
            try:
                # Just click any available dates for now using role
                buttons = await self.page.get_by_role("button").all()
                date_buttons = []
                for button in buttons:
                    text = await button.text_content()
                    if text and "/08/" in text:
                        date_buttons.append(button)

                if len(date_buttons) >= 2:
                    await date_buttons[0].click()
                    await asyncio.sleep(0.5)
                    await date_buttons[1].click()
                    print("DEBUG: Used fallback date selection")
                else:
                    print("DEBUG: Not enough date buttons found")
            except Exception:
                print("DEBUG: All date selection methods failed")

    async def _set_guests(self, guests: int) -> None:
        """Set number of guests based on recorded test."""
        print(f"DEBUG: Setting guests to {guests}")

        try:
            # Based on new recording - guest controls are directly available after Apply
            print("DEBUG: Looking for guest increase buttons...")
            await self._debug_screenshot("guest_controls_available")

            # First, let's inspect what's actually on the page
            await self._log_page_state("Before guest selection")

            # Calculate how many times to click increase adults button
            # Default is probably 2 adults, so if guests > 2, click increase button
            adults_to_add = max(0, guests - 2)

            # Increase adults if needed with proper delays
            for i in range(adults_to_add):
                try:
                    print(
                        f"DEBUG: Attempting to increase adults ({i+1}/{adults_to_add})"
                    )

                    # Check if button exists and is visible
                    button = self.page.get_by_role(
                        "button", name="Increase number of adults"
                    )
                    is_visible = await button.is_visible(timeout=2000)
                    print(f"DEBUG: Increase adults button visible: {is_visible}")

                    if is_visible:
                        await button.click(timeout=5000)
                        print(
                            f"DEBUG: Successfully clicked increase adults button ({i+1}/{adults_to_add})"
                        )
                        await asyncio.sleep(0.5)
                        await self._debug_screenshot(f"after_increase_adults_{i+1}")
                        await self._log_page_state(f"After increase adults {i+1}")
                        await asyncio.sleep(1)  # Longer delay between clicks
                    else:
                        print("DEBUG: Increase adults button not visible")
                        break

                except Exception as e:
                    print(f"DEBUG: Failed to increase adults: {e}")
                    # Try alternative selector
                    try:
                        plus_buttons = await self.page.query_selector_all(
                            "button:has-text('+')"
                        )
                        print(f"DEBUG: Found {len(plus_buttons)} + buttons")
                        if plus_buttons:
                            await plus_buttons[0].click()
                            print(
                                f"DEBUG: Used fallback + button for adults ({i+1}/{adults_to_add})"
                            )
                            await asyncio.sleep(1)
                        else:
                            print("DEBUG: No + buttons found")
                            break
                    except Exception as e2:
                        print(f"DEBUG: Fallback also failed: {e2}")
                        break

            # Wait a moment before applying
            await asyncio.sleep(1)

            # Apply the person picker selection
            try:
                await self.page.get_by_test_id("ApplyButtonPersonPicker").click(
                    timeout=5000
                )
                print("DEBUG: Applied person picker selection")
            except Exception as e:
                print(f"DEBUG: Failed to apply person picker: {e}")
                # Try alternative apply button
                try:
                    await self.page.click("button:has-text('Apply')", timeout=3000)
                    print("DEBUG: Used fallback Apply button")
                except:
                    print("DEBUG: Could not find any Apply button")

        except Exception as e:
            print(f"DEBUG: Guest selection failed: {e}")
            # Don't fail the whole search if guest selection fails
            pass

    async def _apply_filter(self, filter_type: str) -> None:
        """Apply a property type filter."""
        filter_selector = self.selectors.get_filter_selector(filter_type)
        try:
            await self.page.click(filter_selector, timeout=3000)
        except TimeoutError:
            # Filter might not be visible on homepage
            pass

    async def _wait_for_results(self) -> None:
        """Wait for search results to load."""
        try:
            # Wait for either property cards or recommended section
            await self.page.wait_for_selector(
                f"{self.selectors.PROPERTY_CARDS}, {self.selectors.RECOMMENDED_SECTION}",
                timeout=self.timeout,
            )
        except TimeoutError:
            # Results might take longer or have different structure
            await asyncio.sleep(3)

    async def _parse_properties(self) -> List[Property]:
        """Parse property information from the current page."""
        properties = []

        # Look for property cards with the correct selector
        print(
            f"DEBUG: Looking for properties with selector: {self.selectors.PROPERTY_CARDS}"
        )
        property_elements = await self.page.query_selector_all(
            self.selectors.PROPERTY_CARDS
        )
        print(f"DEBUG: Found {len(property_elements)} property elements")

        # If no elements found with specific selector, try broader search
        if len(property_elements) == 0:
            print(
                "DEBUG: No properties found with specific selector, trying broader search..."
            )
            property_elements = await self.page.query_selector_all("a[href*='/go/']")
            print(
                f"DEBUG: Found {len(property_elements)} properties with broader selector"
            )

        for i, element in enumerate(property_elements):
            try:
                print(f"DEBUG: Processing property {i+1}/{len(property_elements)}")
                property_data = await self._extract_property_data(element)
                if property_data:
                    properties.append(property_data)
                    print(
                        f"DEBUG: Successfully parsed property: {property_data.title[:50]}..."
                    )
                else:
                    print(f"DEBUG: Failed to extract data from property {i+1}")
            except Exception as e:
                print(f"Error parsing property {i+1}: {e}")
                continue

        return properties

    async def _extract_property_data(self, element) -> Optional[Property]:
        """Extract comprehensive property data from a single property element."""
        try:
            # Extract title from h3 element
            title_element = await element.query_selector("h3")
            title = (
                await title_element.text_content()
                if title_element
                else "Unknown Property"
            )

            # Extract location from LocationLine
            location_elements = await element.query_selector_all(
                "[data-testid='LocationLine'] span"
            )
            location = "Unknown Location"
            for loc_elem in location_elements:
                text = await loc_elem.text_content()
                if text and text.strip() and not text.strip() in ["•", ""]:
                    location = text.strip()
                    break

            # Extract pricing information
            price_element = await element.query_selector(
                "[data-testid='Offer__TotalPrice']"
            )
            total_price = await price_element.text_content() if price_element else None

            # Extract original price (if discounted)
            original_price_element = await element.query_selector(
                ".text-error.line-through"
            )
            original_price = (
                await original_price_element.text_content()
                if original_price_element
                else None
            )

            # Extract discount badge
            discount_element = await element.query_selector(
                "span:has-text('deal'), span:has-text('discount')"
            )
            discount_badge = (
                await discount_element.text_content() if discount_element else None
            )

            # Extract nights duration for per-night calculation
            nights_elements = await element.query_selector_all(".text-grey-700")
            nights_text = None
            for night_elem in nights_elements:
                text = await night_elem.text_content()
                if text and "night" in text.lower():
                    nights_text = text
                    break

            # Extract rating information
            rating_section = await element.query_selector(
                "[data-elem-tracking-id='RATING']"
            )
            rating = None
            rating_text = None
            review_count = None
            location_rating = None

            if rating_section:
                # Extract rating score and text from the star badge
                rating_badge = await rating_section.query_selector(".bg-primary span")
                if rating_badge:
                    badge_text = await rating_badge.text_content()
                    if badge_text and "·" in badge_text:
                        parts = badge_text.split("·")
                        if len(parts) >= 2:
                            try:
                                rating = float(parts[0].strip())
                                rating_text = parts[1].strip()
                            except ValueError:
                                pass

                # Extract review count and location rating from grey text elements
                grey_elements = await rating_section.query_selector_all(
                    ".text-grey-800"
                )
                for grey_elem in grey_elements:
                    text = await grey_elem.text_content()
                    if text:
                        if "review" in text.lower():
                            import re

                            match = re.search(r"(\d+)\s*review", text)
                            if match:
                                review_count = int(match.group(1))
                        elif "location" in text.lower():
                            location_rating = text

            # Extract distance information
            distance_to_center = None
            distance_to_coast = None

            distance_elements = await element.query_selector_all(
                "[data-testid='DistanceInfo']"
            )
            for dist_elem in distance_elements:
                text = await dist_elem.text_content()
                if text:
                    if "city" in text.lower() or "center" in text.lower():
                        distance_to_center = text.strip()
                    elif "coast" in text.lower() or "beach" in text.lower():
                        distance_to_coast = text.strip()

            # Extract property details from USPS section
            max_guests = None
            bedrooms = None
            area_sqm = None
            amenities = []

            usps_elements = await element.query_selector_all(
                "[data-elem-tracking-id='USPS'] div"
            )
            for usp_elem in usps_elements:
                text = await usp_elem.text_content()
                if text and text.strip():
                    text = text.strip()
                    # Parse specific details
                    if "sleeps" in text.lower() and "pers" in text.lower():
                        import re

                        match = re.search(r"sleeps\s+(\d+)", text.lower())
                        if match:
                            max_guests = int(match.group(1))
                    elif "bedroom" in text.lower():
                        import re

                        match = re.search(r"(\d+)\s*bedroom", text.lower())
                        if match:
                            bedrooms = int(match.group(1))
                    elif "m²" in text:
                        import re

                        match = re.search(r"(\d+)\s*m²", text)
                        if match:
                            area_sqm = int(match.group(1))
                    else:
                        amenities.append(text)

            # Extract features (WiFi, AC, Kitchen, etc.)
            features = []
            feature_elements = await element.query_selector_all(
                ".flex.flex-wrap.text-xs.text-grey-800 span"
            )
            for feat_elem in feature_elements:
                text = await feat_elem.text_content()
                if text and text.strip() and not text.strip() in ["•", ""]:
                    features.append(text.strip())

            # Extract tags (Great for kids, etc.)
            tags = []
            button_elements = await element.query_selector_all("button")
            for button_elem in button_elements:
                button_text = await button_elem.text_content()
                if button_text and "Great for kids" in button_text:
                    tags.append("Great for kids")

            # Extract availability notice
            availability_notice = None
            error_elements = await element.query_selector_all(".text-error")
            for error_elem in error_elements:
                text = await error_elem.text_content()
                if text and ("luck" in text.lower() or "demand" in text.lower()):
                    availability_notice = text
                    break

            # Extract image URL
            image_element = await element.query_selector(
                "img[alt*='Holiday'], img[alt*='apartment'], img[alt*='home'], img"
            )
            image_url = (
                await image_element.get_attribute("src") if image_element else None
            )

            # Extract property URL for ID
            property_url = await element.get_attribute("href")

            # Extract provider name from best price label
            provider = None
            provider_element = await element.query_selector(".WL--BestPriceLabel")
            if provider_element:
                provider_text = await provider_element.text_content()
                if provider_text and "Best price:" in provider_text:
                    provider = provider_text.replace("Best price:", "").strip()

            return Property(
                id=property_url,
                title=title.strip(),
                location=location.strip(),
                total_price=total_price.strip() if total_price else None,
                original_price=original_price.strip() if original_price else None,
                discount_badge=discount_badge.strip() if discount_badge else None,
                rating=rating,
                rating_text=rating_text,
                review_count=review_count,
                location_rating=location_rating,
                max_guests=max_guests,
                bedrooms=bedrooms,
                area_sqm=area_sqm,
                distance_to_center=distance_to_center,
                distance_to_coast=distance_to_coast,
                amenities=amenities,
                features=features,
                tags=tags,
                availability_notice=availability_notice,
                image_url=image_url,
                property_type="Holiday Rental",
                provider=provider,
            )

        except Exception as e:
            print(f"Error extracting property data: {e}")
            import traceback

            traceback.print_exc()
            return None

    async def _debug_screenshot(self, name: str) -> None:
        """Take a screenshot for debugging purposes."""
        if self.debug and self.page:
            try:
                await self.page.screenshot(path=f"debug_{name}.png")
                print(f"DEBUG: Screenshot saved as debug_{name}.png")
            except Exception as e:
                print(f"DEBUG: Failed to take screenshot: {e}")

    async def _log_page_state(self, context: str) -> None:
        """Log current page state for debugging."""
        if not self.page:
            return

        try:
            print(f"DEBUG: === Page State - {context} ===")

            # Log current URL
            url = self.page.url
            print(f"DEBUG: Current URL: {url}")

            # Log visible buttons with text containing 'Increase' or '+'
            increase_buttons = await self.page.query_selector_all(
                "button:has-text('Increase'), button:has-text('+')"
            )
            print(f"DEBUG: Found {len(increase_buttons)} increase/+ buttons")

            for i, button in enumerate(increase_buttons[:5]):  # Limit to first 5
                try:
                    text = await button.text_content()
                    is_visible = await button.is_visible()
                    print(f"DEBUG: Button {i}: '{text}' - visible: {is_visible}")
                except:
                    print(f"DEBUG: Button {i}: Could not get details")

            # Look for Apply buttons
            apply_buttons = await self.page.query_selector_all(
                "button:has-text('Apply'), [data-testid*='Apply']"
            )
            print(f"DEBUG: Found {len(apply_buttons)} Apply buttons")

            for i, button in enumerate(apply_buttons[:3]):
                try:
                    text = await button.text_content()
                    is_visible = await button.is_visible()
                    testid = await button.get_attribute("data-testid")
                    print(
                        f"DEBUG: Apply Button {i}: '{text}' - visible: {is_visible} - testid: {testid}"
                    )
                except:
                    print(f"DEBUG: Apply Button {i}: Could not get details")

            print(f"DEBUG: === End Page State ===")

        except Exception as e:
            print(f"DEBUG: Failed to log page state: {e}")

    async def get_property_details(self, property_id: str) -> Optional[Dict[str, Any]]:
        """Get detailed information about a specific property."""
        # This would be implemented to navigate to a property detail page
        # For now, return None as we're focusing on search functionality
        return None
