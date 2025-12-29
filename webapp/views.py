import random
from django.shortcuts import render, redirect,get_object_or_404
from django.http import JsonResponse,HttpResponseBadRequest
from django.contrib import messages
from django.views.decorators.http import require_POST
from django.urls import reverse
from django.db import IntegrityError,transaction
from django.contrib.auth import login,logout
from django.contrib.auth.decorators import login_required
from django.conf import settings
import os
import uuid
import json
from django.utils.text import slugify
from .models import User, BusinessRegistration
from django.views.decorators.csrf import csrf_exempt  # DON'T use csrf_exempt in prod
from django.core.files.storage import default_storage
from django.core.files.base import ContentFile
from django.core.files.images import get_image_dimensions


from decimal import Decimal, InvalidOperation
import string

from .utils import send_otp_sms  # or from same file


from django.db.models import Count, Q

from .models import Category,Product,Group,Payment,Member


def login_page(request):
    # render the page that contains phone-login + OTP overlay
    return render(request, 'login.html')

def logout_view(request):
    logout(request)   # <-- Session clear + user logout
    return redirect(reverse('login_page'))


@require_POST
def send_otp(request):
    phone = request.POST.get('phone') or request.POST.get('phone_number')
    if not phone:
        return JsonResponse({'ok': False, 'error': 'Please provide phone number'}, status=400)

    # (Optional) Normalize phone here (strip spaces, country code rules, etc.)
    phone = phone.strip()

    # generate OTP (4 digits)
    otp = f"{random.randint(1000, 9999)}"
    request.session['otp'] = otp
    request.session['otp_phone'] = phone
    # optionally set expiry timestamp
    # request.session['otp_expires'] = (time.time() + 300)

    # MOCK sending SMS: print to console for dev
    send_otp_sms(phone, otp)
    print(f"DEBUG: OTP for {phone} is {otp}")

    return JsonResponse({'ok': True, 'phone': phone})


@require_POST
def verify_otp(request):
    entered = (request.POST.get('otp') or '').strip()
    otp = request.session.get('otp')
    phone = request.session.get('otp_phone')

    # Basic checks
    if not otp or not phone:
        return JsonResponse({'ok': False, 'error': 'No OTP in session. Please request a new OTP.'}, status=400)

    if entered == otp:
        # Clear OTP from session
        request.session.pop('otp', None)
        request.session.pop('otp_phone', None)

        # Create or get user by phone
        user, created = User.objects.get_or_create(phone=phone)

        # Ensure we provide a backend when logging in programmatically.
        # Use first backend from settings (commonly 'django.contrib.auth.backends.ModelBackend')
        backend = None
        try:
            backend = settings.AUTHENTICATION_BACKENDS[0]
        except Exception:
            backend = 'django.contrib.auth.backends.ModelBackend'

        # Some Django versions accept login(request, user, backend=backend)
        # We'll set user.backend and also pass backend arg for compatibility.
        user.backend = backend
        login(request, user, backend=backend)

        # Now check if business details exist for this user
        try:
            business = BusinessRegistration.objects.get(user=user)
            # Already registered → Go to Dashboard
            return JsonResponse({
                'ok': True,
                'redirect': reverse('dashboard')  # use named url
            })
        except BusinessRegistration.DoesNotExist:
            # Not registered → Go to select-amount page (or registration)
            # Update the name if you use a different url name
            return JsonResponse({
                'ok': True,
                'redirect': reverse('select_account') if 'select_account' in [u.name for u in []] else '/select-account/'
            })

    return JsonResponse({'ok': False, 'error': 'Invalid OTP'}, status=400)


@login_required
def register_business_view(request):
    # Form data to pass back to the template (for sticky fields)
    context = {}

    # If the form is submitted (POST request)
    if request.method == 'POST':
        # 1. Get data directly from POST request
        full_name = request.POST.get('full_name', '').strip()
        business_type = request.POST.get('business_type', '').strip()
        business_name = request.POST.get('business_name', '').strip()
        business_email = request.POST.get('business_email', '').strip()

        # Pass data back to context to keep fields filled on error
        context = {
            'full_name': full_name,
            'business_type': business_type,
            'business_name': business_name,
            'business_email': business_email,
        }

        # 2. Simple Manual Validation
        if not full_name or not business_type or not business_name:
            context['error_message'] = "All fields are required. Please fill them out."
            return render(request, 'registration_form.html', context)

        if business_type not in ['Individual', 'Organization']:
            context['error_message'] = "Invalid business type selected."
            return render(request, 'registration_form.html', context)

        # 3. Save to Model (associate with logged-in user)
        try:
            BusinessRegistration.objects.create(
                user=request.user,               # <-- link business to user
                full_name=full_name,
                business_type=business_type,
                business_email=business_email,
                business_name=business_name
            )

            # 4. Success - Redirect to the next page
            return redirect(reverse('dashboard'))

        except IntegrityError:
            # Handles errors like 'business_name' already exists (due to unique=True in model)
            context['error_message'] = "This business name is already registered. Please choose another one."
            return render(request, 'registration_form.html', context)
        except Exception as e:
            # Handle other potential database errors
            context['error_message'] = f"An unexpected error occurred: {e}"
            return render(request, 'registration_form.html', context)
    # For a GET request, just render the empty form
    return render(request, 'registration_form.html', context)


@login_required
def dashboard(request):
    try:
        data = BusinessRegistration.objects.get(user=request.user)
        a=(data.full_name)[0]
        
        
        #groups = Group.objects.all()
    except BusinessRegistration.DoesNotExist:
        # Option A: create an empty record so template can safely use it:
        data = BusinessRegistration.objects.create(user=request.user, business_name='') 
        # OR Option B: set to None and handle in template:
        # data = None

    context = {'mydata': data,'first':a}
    return render(request, 'dashboard.html', context)


@login_required
@require_POST
def upload_logo(request):
    file = request.FILES.get('logo')
    if not file:
        return JsonResponse({'ok': False, 'error': 'No file uploaded'}, status=400)

    if file.content_type not in ('image/png', 'image/jpeg'):
        return JsonResponse({'ok': False, 'error': 'Only PNG/JPEG allowed'}, status=400)
    if file.size > 5 * 1024 * 1024:
        return JsonResponse({'ok': False, 'error': 'File too large (max 5MB)'}, status=400)

    bp, created = BusinessRegistration.objects.get_or_create(user=request.user)
    bp.logo.save(file.name, file, save=True)

    try:
        get_image_dimensions(bp.logo)
    except Exception:
        bp.logo.delete(save=True)
        return JsonResponse({'ok': False, 'error': 'Uploaded file is not a valid image'}, status=400)

    logo_url = request.build_absolute_uri(bp.logo.url)
    return JsonResponse({'ok': True, 'url': logo_url})




# If you have a Product model, import it to show count per category
# from .models import Product

def is_ajax(request):
    return request.headers.get('x-requested-with') == 'XMLHttpRequest'

def category_list(request):
    # annotate product_count if you have Product FK named 'product' or 'products' adjust as needed
    # using Count on a related_name "products" is common; replace 'product' with your related_name
    try:
        categories = Category.objects.all().annotate(product_count=Count('product'))
    except Exception:
        categories = Category.objects.all().annotate(product_count=Count('id') * 0)  # fallback: zero counts

    context = {
        "categories": categories,
        "query": request.GET.get("q", ""),
        "status": request.GET.get("status", "all"),
    }
    return render(request, "categories/category_list.html", context)


@require_POST
def create_category(request):
    # Accepts form-data from AJAX
    name = request.POST.get("name", "").strip()
    description = request.POST.get("description", "").strip()
    is_active = request.POST.get("is_active") in ("1", "true", "True", "on")
    parent_id = request.POST.get("parent")

    if not name:
        return JsonResponse({"ok": False, "error": "Name required"}, status=400)

    slug = request.POST.get("slug") or slugify(name)

    parent = None
    if parent_id:
        try:
            parent = Category.objects.get(id=parent_id)
        except Category.DoesNotExist:
            parent = None

    cat = Category.objects.create(
        name=name,
        slug=slug,
        description=description,
        parent=parent,
        is_active=is_active
    )

    payload = {
        "ok": True,
        "category": {
            "id": cat.id,
            "name": cat.name,
            "slug": cat.slug,
            "description": cat.description,
            "is_active": cat.is_active,
            "product_count": 0,
        }
    }
    return JsonResponse(payload)


@require_POST
def toggle_category_active(request, slug):
    cat = get_object_or_404(Category, slug=slug)
    cat.is_active = not cat.is_active
    cat.save()
    return JsonResponse({"ok": True, "is_active": cat.is_active})


@require_POST
def update_category(request, slug):
    cat = get_object_or_404(Category, slug=slug)
    name = request.POST.get("name", "").strip()
    description = request.POST.get("description", "").strip()
    is_active = request.POST.get("is_active") in ("1", "true", "True", "on")
    new_slug = request.POST.get("slug", "").strip() or cat.slug
    parent_id = request.POST.get("parent")

    if not name:
        return JsonResponse({"ok": False, "error": "Name required"}, status=400)

    parent = None
    if parent_id:
        try:
            parent = Category.objects.get(id=parent_id)
        except Category.DoesNotExist:
            parent = None

    cat.name = name
    cat.description = description
    cat.is_active = is_active
    cat.slug = new_slug
    cat.parent = parent
    cat.save()

    return JsonResponse({
        "ok": True,
        "category": {
            "id": cat.id,
            "name": cat.name,
            "slug": cat.slug,
            "description": cat.description,
            "is_active": cat.is_active,
        }
    })


@require_POST
def delete_category(request, slug):
    cat = get_object_or_404(Category, slug=slug)
    cat.delete()
    return JsonResponse({"ok": True})



def get_categories_context():
    return Category.objects.filter(is_active=True).order_by('name')



def product_list(request):
    """Lists all products and categories for filter."""
    products = Product.objects.filter().select_related('category').order_by('-created_at')
    
    context = {
        'products': products,
        'categories': get_categories_context(),
    }
    return render(request, 'product/product_list.html', context)



def generate_unique_slug(name):
    base = slugify(name)[:230]  # keep within max_length
    slug = base
    suffix = 1
    while Product.objects.filter(slug=slug).exists():
        slug = f"{base}-{suffix}"
        suffix += 1
    return slug

def generate_sku_if_missing(proposed_sku=None):
    if proposed_sku:
        # optionally normalize/upper it
        return proposed_sku.strip()
    # generate random SKU
    rand = ''.join(random.choices(string.ascii_uppercase + string.digits, k=8))
    return f"SKU-{rand}"

def product_create(request):
    categories = Category.objects.all()

    if request.method == 'POST':
        name = request.POST.get('name', '').strip()
        sku = request.POST.get('sku', '').strip() or None
        category_id = request.POST.get('category')
        description = request.POST.get('description', '').strip()
        price_raw = request.POST.get('price', '0')
        discount_price_raw = request.POST.get('discount_price', '').strip()
        stock_raw = request.POST.get('stock', '0')
        is_active = request.POST.get('is_active') == 'on'
        image = request.FILES.get('image')

        errors = {}
        if not name or len(name) < 3:
            errors['name'] = "Product name is required and must be at least 3 characters."

        # Price validation to Decimal
        try:
            price = Decimal(price_raw)
            if price <= 0:
                errors['price'] = "Price must be a positive number."
        except (InvalidOperation, TypeError):
            errors['price'] = "Enter a valid price."

        discount_price = None
        if discount_price_raw:
            try:
                discount_price = Decimal(discount_price_raw)
                if discount_price < 0:
                    errors['discount_price'] = "Invalid discount price."
            except (InvalidOperation, TypeError):
                errors['discount_price'] = "Enter a valid discount price."

        try:
            stock = int(stock_raw)
            if stock < 0:
                errors['stock'] = "Stock cannot be negative."
        except (ValueError, TypeError):
            errors['stock'] = "Enter a valid integer for stock."

        if errors:
            context = {
                'title': 'Create New Product',
                'categories': categories,
                'errors': errors,
                'data': request.POST
            }
            return render(request, 'product/product_create.html', context)

        # process category
        category_instance = None
        if category_id:
            category_instance = get_object_or_404(Category, pk=category_id)

        # prepare slug and sku
        slug = generate_unique_slug(name)
        sku_final = generate_sku_if_missing(sku)

        try:
            with transaction.atomic():
                product = Product.objects.create(
                    name=name,
                    sku=sku_final,
                    category=category_instance,
                    description=description,
                    price=price,
                    discount_price=discount_price,
                    stock=stock,
                    is_active=is_active,
                    image=image,
                    slug=slug
                )
            return redirect('product_list')
        except IntegrityError as e:
            # likely duplicate SKU/slug
            errors['general'] = "A product with same SKU/slug already exists. Please try different name or SKU."
            # optionally log(e)
        except Exception as e:
            errors['general'] = f"An unexpected error occurred: {e}"

        context = {
            'title': 'Create New Product',
            'categories': categories,
            'errors': errors,
            'data': request.POST
        }
        return render(request, 'product/product_create.html', context)

    context = {'title': 'Create New Product', 'categories': categories}
    return render(request, 'product/product_create.html', context)


def product_view(request, slug):
    """View details of a single product."""
    product = get_object_or_404(Product, slug=slug, is_active=True)
    return render(request, 'product/product_view.html', {'product': product})

def product_update(request, slug):
    """Handle product update using normal HTML POST data."""
    product = get_object_or_404(Product, slug=slug)
    categories = get_categories_context()

    if request.method == 'POST':
        # 1. Manual Data Extraction (same as create, but we update the existing object)
        name = request.POST.get('name')
        sku = request.POST.get('sku')
        category_id = request.POST.get('category')
        description = request.POST.get('description')
        price = request.POST.get('price')
        discount_price = request.POST.get('discount_price')
        stock = request.POST.get('stock')
        is_active = request.POST.get('is_active') == 'on'
        image = request.FILES.get('image')
        
        # 2. Basic Validation (More extensive validation required in production)
        errors = {}
        if not name or len(name) < 3:
            errors['name'] = "Product name is required and must be at least 3 characters."
        if not price or float(price) <= 0:
             errors['price'] = "Price must be a positive number."

        if errors:
            context = {
                'title': f'Update Product: {product.name}',
                'categories': categories,
                'errors': errors,
                'product': product, # Pass original object for default values
                'data': request.POST # Pass back new data
            }
            return render(request, 'product/product_update.html', context)

        # 3. Data Processing & Saving
        try:
            category_instance = get_object_or_404(Category, pk=category_id) if category_id else None

            product.name = name
            product.sku = sku
            product.category = category_instance
            product.description = description
            product.price = float(price)
            product.discount_price = float(discount_price) if discount_price else None
            product.stock = int(stock)
            product.is_active = is_active
            
            # Handle image update/clear
            if image:
                product.image = image
            # Note: We don't change the slug if the name changes, unless explicitly desired.

            product.save()
            return redirect('product_list')

        except IntegrityError:
            errors['general'] = "A product with this name/SKU already exists."
        except Exception as e:
            errors['general'] = f"An unexpected error occurred: {e}"
        
        context = {
            'title': f'Update Product: {product.name}',
            'categories': categories,
            'errors': errors,
            'product': product,
            'data': request.POST
        }
        return render(request, 'product/product_update.html', context)

    # GET Request
    context = {'title': f'Update Product: {product.name}', 'product': product, 'categories': categories}
    return render(request, 'product/product_update.html', context)

def product_delete(request, slug):
    """Handles product deletion (POST only from modal)."""
    product = get_object_or_404(Product, slug=slug)
    if request.method == 'POST':
        # Setting is_active to False (Soft Delete)
        
        product.delete()
        return redirect('product_list')
    return redirect('product_list')



#members
from django.shortcuts import render, redirect
from django.db.models import Sum
from .models import Member, Group, Category, Product, Payment # Unga models.py irunthu import pannavum
from django.contrib import messages
from decimal import Decimal
from datetime import date, timedelta
import logging

# Logger setup (debugging kku help pannum)
logger = logging.getLogger(__name__)

def create_member(request):
    """
    Handles GET (display form) and POST (save member and initial payment) requests.
    """
    # --- GET Request: Form Display ---
    if request.method == 'GET':
        context = {
            'groups': Group.objects.all(),
            'categories': Category.objects.all(),
            'products': Product.objects.all(),
            'page_title': 'Create New Member',
        }
        return render(request, 'members/create_member.html', context)

    # --- POST Request: Data Saving ---
    if request.method == 'POST':
        try:
            # 1. Member Basic Fields
            full_name = request.POST.get('full_name')
            group_id = request.POST.get('group')
            total_amount_str = request.POST.get('total_amount', '0.00')

            # Validation (Optional: Ensure required fields are present)
            if not full_name or not group_id:
                messages.error(request, 'Full Name and Group are required fields.')
                return redirect('create_member') # Redirect back to form

            # 2. Create Member Record
            member = Member.objects.create(
                # Ensure User is handled correctly. Assuming request.user exists and is authenticated.
                owner=request.user if request.user.is_authenticated else None,
                full_name=full_name,
                phone=request.POST.get('phone'),
                email=request.POST.get('email'),
                group_id=group_id, # Foreign Key ID
                notes=request.POST.get('notes'),
                
                # File Handling (request.FILES)
                profile_image=request.FILES.get('profile_image'),
                kyc_document=request.FILES.get('kyc_document'),
            )
            logger.info(f"Member created: {member.full_name}")

            # 3. Add Many-to-Many Products
            product_ids = request.POST.get('products') # Comma-separated string from HTML
            if product_ids:
                # Map the comma-separated string to a list of IDs and set them
                id_list = [int(i) for i in product_ids.split(',') if i.isdigit()]
                member.products.set(id_list)
                logger.info(f"Products linked: {id_list}")

            # 4. Initial Payment Creation
            total_amount = Decimal(total_amount_str)
            fee_collection_day_info = request.POST.get('fee_collection_day')

            # --- Due Date Estimation Logic ---
            due_date = None
            
            # Simple logic for setting a starting due_date based on schedule
            if fee_collection_day_info and "Monthly" in fee_collection_day_info:
                # Set due date roughly one month from today for the first payment
                # Note: For production, this needs robust date logic (e.g., handling 31st)
                due_date = date.today() + timedelta(days=30)
            elif fee_collection_day_info and "Once" in fee_collection_day_info:
                # Try to parse date if 'Once' is selected (e.g., "Once:2025-12-15")
                try:
                    date_str = fee_collection_day_info.split(':')[1]
                    due_date = date.fromisoformat(date_str)
                except (IndexError, ValueError):
                    pass # Keep due_date None if parsing fails

            if total_amount > 0:
                Payment.objects.create(
                    member=member,
                    amount=total_amount,
                    paid_amount=Decimal('0.00'), # Initial payment is 0 (due)
                    due_date=due_date,
                    note=f"Initial fee for products/services. Schedule: {fee_collection_day_info}",
                )
                logger.info(f"Payment created for {member.full_name} with amount: {total_amount}")
            
            # Success Message
            messages.success(request, f'Member "{member.full_name}" and initial payment schedule created successfully!')
            return redirect('member_list') # Redirect to the list view (as setup earlier)

        except Exception as e:
            logger.error(f"Error during member creation: {e}", exc_info=True)
            messages.error(request, f'Error creating member. Please check inputs. Error: {e}')
            # Redirect back to the form if there's an error
            return redirect('create_member')

# --- Member List View (Optional: For completeness) ---
def member_list(request):
    """
    Simple, safe member list view — always returns an HttpResponse.
    Uses select_related/prefetch_related for small optimization.
    """
    members = Member.objects.select_related('group', 'owner').prefetch_related('products').order_by('-id')
    context = {
        "members": members,
    }
    return render(request, "members/member.html", context)



#event

def event_list(request):
    data = BusinessRegistration.objects.get(user=request.user)
    context={'mydata':data}
    return render(request,'event/event_list.html',context)



from django.shortcuts import render, redirect, get_object_or_404
from .models import Group
from django.contrib import messages

# 1. Group List View
def group_list(request):
    groups = Group.objects.all()
    return render(request, 'groups/group_list.html', {'groups': groups})

# 2. Group Create View
def group_create(request):
    if request.method == "POST":
        name = request.POST.get('name')
        description = request.POST.get('description')
        owner_id = request.POST.get('owner') # User ID dropdown-la irunthu varum
        is_active = request.POST.get('is_active') == 'on' # Checkbox logic
        
        Group.objects.create(
            name=name,
            description=description,
            owner_id=owner_id,
            is_active=is_active
        )
        messages.success(request, "Group created successfully!")
        return redirect('group_list')
    
    return render(request, 'groups/group_form.html')

# 3. Group Update View
def group_update(request, pk):
    group = get_object_or_404(Group, pk=pk)
    
    if request.method == "POST":
        group.name = request.POST.get('name')
        group.description = request.POST.get('description')
        group.is_active = request.POST.get('is_active') == 'on'
        # Owner update panna user model venum, simple-ah handle panrom
        group.save()
        
        messages.info(request, "Group updated successfully!")
        return redirect('group_list')
        
    return render(request, 'groups/group_form.html', {'group': group})

# 4. Group Delete View
def group_delete(request, pk):
    group = get_object_or_404(Group, pk=pk)
    if request.method == "POST":
        group.delete()
        messages.error(request, "Group deleted!")
        return redirect('group_list')
    
    return render(request, 'groups/group_confirm_delete.html', {'group': group})