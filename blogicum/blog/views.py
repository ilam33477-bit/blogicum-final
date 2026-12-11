"""Blog and profile request handlers."""

from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .forms import CommentForm, PostForm, ProfileForm
from .models import Category, Comment, Post

POSTS_PER_PAGE = 10
User = get_user_model()


def public_posts():
    """Filter out hidden, uncategorized and future publications."""
    return Q(
        is_published=True,
        category__is_published=True,
        pub_date__lte=timezone.now(),
    )


def post_cards():
    """Load relationships and counts needed by each post card."""
    return Post.objects.select_related(
        'author', 'category', 'location',
    ).annotate(comment_count=Count('comments')).order_by('-pub_date', '-pk')


def paginate(request, posts):
    """Provide one ordered page of posts."""
    return Paginator(posts, POSTS_PER_PAGE).get_page(request.GET.get('page'))


def visible_post(request, post_id):
    """Include private publications only for their author."""
    visibility = public_posts()
    if request.user.is_authenticated:
        visibility |= Q(author=request.user)
    return get_object_or_404(
        Post.objects.select_related('author', 'category', 'location'),
        visibility, pk=post_id,
    )


def index(request):
    """Display published posts on the front page."""
    posts = post_cards().filter(public_posts())
    return render(request, 'blog/index.html', {'page_obj': paginate(request, posts)})


def category_posts(request, category_slug):
    """Display published posts in one visible category."""
    category = get_object_or_404(Category, slug=category_slug, is_published=True)
    posts = post_cards().filter(public_posts(), category=category)
    return render(request, 'blog/category.html', {
        'category': category,
        'page_obj': paginate(request, posts),
    })


def profile(request, username):
    """Show public profile fields and posts the viewer may see."""
    owner = get_object_or_404(User, username=username)
    posts = post_cards().filter(author=owner)
    if request.user != owner:
        posts = posts.filter(public_posts())
    return render(request, 'blog/profile.html', {
        'profile': owner,
        'page_obj': paginate(request, posts),
    })


@login_required
def edit_profile(request):
    """Let the signed-in user edit their own profile."""
    form = ProfileForm(
        request.POST if request.method == 'POST' else None, instance=request.user,
    )
    if form.is_valid():
        form.save()
        return redirect('blog:profile', username=request.user.username)
    return render(request, 'blog/user.html', {'form': form})


def post_detail(request, post_id):
    """Show a post and its comments."""
    post = visible_post(request, post_id)
    return render_post(request, post, CommentForm())


def render_post(request, post, form):
    """Render the detail page with an optional bound comment form."""
    return render(request, 'blog/detail.html', {
        'post': post,
        'form': form,
        'comments': post.comments.select_related('author'),
    })


@login_required
def create_post(request):
    """Assign the author on the server and save a new post."""
    form = PostForm(
        data=request.POST if request.method == 'POST' else None,
        files=request.FILES if request.method == 'POST' else None,
    )
    if form.is_valid():
        post = form.save(commit=False)
        post.author = request.user
        post.save()
        return redirect('blog:profile', username=request.user.username)
    return render(request, 'blog/create.html', {'form': form})


@login_required
def edit_post(request, post_id):
    """Update an owned post without changing its author."""
    post = visible_post(request, post_id)
    if post.author_id != request.user.pk:
        return redirect('blog:post_detail', post_id=post.pk)
    form = PostForm(
        data=request.POST if request.method == 'POST' else None,
        files=request.FILES if request.method == 'POST' else None,
        instance=post,
    )
    if form.is_valid():
        form.save()
        return redirect('blog:post_detail', post_id=post.pk)
    return render(request, 'blog/create.html', {'form': form})


@login_required
def delete_post(request, post_id):
    """Confirm and delete an owned post."""
    post = visible_post(request, post_id)
    if post.author_id != request.user.pk:
        return redirect('blog:post_detail', post_id=post.pk)
    if request.method == 'POST':
        post.delete()
        return redirect('blog:profile', username=request.user.username)
    return render(request, 'blog/create.html', {'form': PostForm(instance=post)})


@login_required
@require_POST
def add_comment(request, post_id):
    """Save a comment on a publication visible to the requesting user."""
    post = visible_post(request, post_id)
    form = CommentForm(request.POST)
    if form.is_valid():
        comment = form.save(commit=False)
        comment.post = post
        comment.author = request.user
        comment.save()
        return redirect('blog:post_detail', post_id=post.pk)
    return render_post(request, post, form)


@login_required
def edit_comment(request, post_id, comment_id):
    """Update a comment only if it belongs to its author and this post."""
    post = visible_post(request, post_id)
    comment = get_object_or_404(Comment, pk=comment_id, post=post)
    if comment.author_id != request.user.pk:
        return redirect('blog:post_detail', post_id=post.pk)
    form = CommentForm(
        request.POST if request.method == 'POST' else None, instance=comment,
    )
    if form.is_valid():
        form.save()
        return redirect('blog:post_detail', post_id=post.pk)
    return render(request, 'blog/comment.html', {'form': form, 'comment': comment})


@login_required
def delete_comment(request, post_id, comment_id):
    """Confirm and delete an owned comment on its parent post."""
    post = visible_post(request, post_id)
    comment = get_object_or_404(Comment, pk=comment_id, post=post)
    if comment.author_id != request.user.pk:
        return redirect('blog:post_detail', post_id=post.pk)
    if request.method == 'POST':
        comment.delete()
        return redirect('blog:post_detail', post_id=post.pk)
    return render(request, 'blog/comment.html', {'comment': comment})
