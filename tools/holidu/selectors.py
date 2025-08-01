"""CSS selectors for Holidu website elements."""

from typing import Dict


class HoliduSelectors:
    """CSS selectors for interacting with Holidu website elements."""
    
    # Search form elements (based on Playwright recorder)
    DESTINATION_INPUT = "[data-testid='Searchbar__DestinationInput']"
    PERSON_PICKER = "[data-testid='Searchbar__PersonPickerInput']"
    APPLY_PERSON_PICKER = "[data-testid='ApplyButtonPersonPicker']"
    
    # Cookie banner
    COOKIE_ACCEPT = "[data-testid='CookiesCheckbox__SaveAllButton']"
    
    # Calendar elements
    CALENDAR_POPUP = ".calendar-container, [role='dialog']:has([role='grid'])"
    MONTH_NAV_NEXT = "button[aria-label*='next'], button:has(svg):not([disabled])"
    MONTH_NAV_PREV = "button[aria-label*='prev'], button[aria-label*='previous']"
    DATE_CELL = "[role='gridcell']:not([aria-disabled='true'])"
    APPLY_BUTTON = "button:has-text('Apply')"
    FLEXIBLE_DATE_OPTIONS = "button:has-text('+1 day'), button:has-text('+2 days'), button:has-text('+3 days')"
    
    # Property type filters
    FILTER_PRIVATE_POOL = "text=Private pool"
    FILTER_VACATION_HOUSE = "text=Vacation house"
    FILTER_HOT_TUB = "text=Hot tub"
    FILTER_MOUNTAIN = "text=Mountain"
    FILTER_CHILD_FRIENDLY = "text=Child friendly"
    FILTER_LAKE_VIEW = "text=Lake view"
    FILTER_POOL = "text=Pool"
    FILTER_RARE_FINDS = "text=Rare finds"
    FILTER_SEA_VIEW = "text=Sea view"
    
    # Property results - based on actual search results HTML
    PROPERTY_CARDS = "a[class*='flex h-full w-full items-stretch justify-between rounded-xxl bg-white']"
    PROPERTY_TITLE = "h3"
    PROPERTY_LOCATION = "[data-testid='LocationLine'] span"
    
    # Pricing selectors
    PROPERTY_PRICE = "[data-testid='Offer__TotalPrice'], .OfferPrice"
    ORIGINAL_PRICE = ".text-error.line-through"
    DISCOUNT_BADGE = "span[class*='bg-confirmation']:has-text('deal'), span[class*='bg-confirmation']:has-text('discount')"
    
    # Rating and review selectors
    PROPERTY_RATING = "[data-elem-tracking-id='RATING']"
    RATING_SCORE = "[data-elem-tracking-id='RATING'] .bg-primary span"
    RATING_TEXT = "[data-elem-tracking-id='RATING'] .bg-primary span:contains('·')"
    REVIEW_COUNT = "[data-elem-tracking-id='RATING'] .text-grey-800:contains('review')"
    LOCATION_RATING = "[data-elem-tracking-id='RATING'] .text-grey-800:contains('location')"
    
    # Distance information
    DISTANCE_TO_CENTER = "[data-testid='DistanceInfo']:has(svg) span:contains('city'), [data-testid='DistanceInfo']:has(svg) span:contains('center')"
    DISTANCE_TO_COAST = "[data-testid='DistanceInfo']:has(svg) span:contains('coast'), [data-testid='DistanceInfo']:has(svg) span:contains('beach')"
    
    # Property details
    PROPERTY_IMAGE = "img[alt*='Holiday'], img[alt*='apartment'], img[alt*='home']"
    PROPERTY_AMENITIES = "[data-elem-tracking-id='USPS'] div"
    PROPERTY_FEATURES = ".flex.flex-wrap.text-xs.text-grey-800 span"
    
    # Tags and badges
    GREAT_FOR_KIDS_TAG = "button:has-text('Great for kids')"
    AVAILABILITY_NOTICE = ".text-error:contains('luck'), .text-error:contains('demand')"
    SPECIAL_BADGES = ".bg-primary.text-white, .bg-confirmation"
    
    # Provider information
    PROVIDER_NAME = ".WL--BestPriceLabel span:contains('Best price:')"
    
    # Recommendations section
    RECOMMENDED_SECTION = "section:has-text('Recommended for you')"
    STAR_HOST_BADGE = "text=Star Host"
    
    # Night duration selector
    NIGHTS_DURATION = ".text-grey-700:contains('night')"
    
    # Navigation and layout
    NAVBAR = ".WL--Navbar"
    MAIN_CONTENT = "#root"
    LOADING_SPINNER = "[data-testid*='loading'], .loading"
    
    @classmethod
    def get_date_selector(cls, date_text: str) -> str:
        """Get selector for a specific date in the calendar."""
        return f"[role='gridcell']:has-text('{date_text}'):not([aria-disabled='true'])"
    
    @classmethod
    def get_filter_selector(cls, filter_name: str) -> str:
        """Get selector for a specific property filter."""
        filter_map = {
            "private_pool": cls.FILTER_PRIVATE_POOL,
            "vacation_house": cls.FILTER_VACATION_HOUSE,
            "hot_tub": cls.FILTER_HOT_TUB,
            "mountain": cls.FILTER_MOUNTAIN,
            "child_friendly": cls.FILTER_CHILD_FRIENDLY,
            "lake_view": cls.FILTER_LAKE_VIEW,
            "pool": cls.FILTER_POOL,
            "rare_finds": cls.FILTER_RARE_FINDS,
            "sea_view": cls.FILTER_SEA_VIEW,
        }
        return filter_map.get(filter_name, f"text={filter_name}")
    
    @classmethod
    def get_all_selectors(cls) -> Dict[str, str]:
        """Get all selectors as a dictionary."""
        return {
            name: value for name, value in cls.__dict__.items()
            if isinstance(value, str) and not name.startswith('_')
        }