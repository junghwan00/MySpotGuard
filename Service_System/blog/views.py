from django.shortcuts import render, get_object_or_404, redirect
from django.utils import timezone
from django.db.models import Count
from django.db.models.functions import TruncDate
from datetime import timedelta
from .models import Post
from .forms import PostForm
from rest_framework import viewsets, filters, permissions
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response
from .serializers import PostSerializer
from .permissions import IsAuthorOrReadOnly


def post_list(request):
    posts = Post.objects.filter(
        published_date__lte=timezone.now()
    ).order_by('-published_date')
    return render(request, 'blog/post_list.html', {'posts': posts})


def post_detail(request, pk):
    post = get_object_or_404(Post, pk=pk)
    return render(request, 'blog/post_detail.html', {'post': post})


def post_new(request):
    if request.method == "POST":
        form = PostForm(request.POST)
        if form.is_valid():
            post = form.save(commit=False)
            post.author = request.user
            post.published_date = timezone.now()
            post.save()
            return redirect('post_detail', pk=post.pk)
    else:
        form = PostForm()
    return render(request, 'blog/post_edit.html', {'form': form})


def post_edit(request, pk):
    post = get_object_or_404(Post, pk=pk)
    if request.method == "POST":
        form = PostForm(request.POST, instance=post)
        if form.is_valid():
            post = form.save(commit=False)
            post.author = request.user
            post.published_date = timezone.now()
            post.save()
            return redirect('post_detail', pk=post.pk)
    else:
        form = PostForm(instance=post)
    return render(request, 'blog/post_edit.html', {'form': form})


def js_test(request):
    return render(request, 'blog/js_test.html', {})


# 공통평가 01 - #13 기타 편의기능: 검색/정렬/페이지네이션 + 본인 글 수정·삭제 권한
class PostViewSet(viewsets.ModelViewSet):
    queryset = Post.objects.all()
    serializer_class = PostSerializer
    permission_classes = [IsAuthorOrReadOnly]
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['title', 'text']
    ordering_fields = ['published_date', 'created_date', 'title']
    ordering = ['-published_date']

    def perform_create(self, serializer):
        now = timezone.now()
        serializer.save(author=self.request.user, created_date=now, published_date=now)


# FinalTerm 자유기능(Service), 신규 추가.
# 기존 stats(공통평가02 편의기능#2, 전체 게시글을 보여주는 HTML 대시보드)와는 별개로,
# "도난 의심" 이벤트만 걸러서 물건별/날짜별로 집계해 JSON으로 내려주는 REST API.
# (문제: 전체 게시글 통계만으로는 도난 의심이 구체적으로 어떤 물건에서, 언제
#  몇 번 발생했는지 바로 확인할 수 없었음. Android 쪽에서도 바로 소비 가능하도록
#  HTML이 아닌 JSON으로 제공.)
@api_view(['GET'])
def theft_stats(request):
    theft_posts = Post.objects.filter(title__icontains='도난 의심')
    total = theft_posts.count()
    by_object = list(
        theft_posts.values('title').annotate(count=Count('id')).order_by('-count')
    )
    by_day_qs = (
        theft_posts.annotate(day=TruncDate('created_date'))
        .values('day')
        .annotate(count=Count('id'))
        .order_by('day')
    )
    by_day = [{'day': str(row['day']), 'count': row['count']} for row in by_day_qs]
    return Response({
        'total_theft_alerts': total,
        'by_object_title': by_object,
        'by_day': by_day,
    })


# 로그인한 사용자 정보 확인용 (안드로이드 "서버 설정" 화면에서 로그인 성공 여부/아이디 표시에 사용)
@api_view(['GET'])
@permission_classes([permissions.IsAuthenticated])
def me(request):
    return Response({
        'id': request.user.id,
        'username': request.user.username,
    })


# 공통평가 02 - 편의기능#2: 감지 통계 대시보드
def stats(request):
    posts = Post.objects.all()
    total = posts.count()
    by_title = list(posts.values('title').annotate(count=Count('id')).order_by('-count'))
    max_count = by_title[0]['count'] if by_title else 0
    for row in by_title:
        row['percent'] = int(row['count'] * 100 / max_count) if max_count else 0
    recent = posts.order_by('-created_date')[:10]
    last_24h = posts.filter(created_date__gte=timezone.now() - timedelta(hours=24)).count()
    return render(request, 'blog/stats.html', {
        'total': total,
        'by_title': by_title,
        'recent': recent,
        'last_24h': last_24h,
    })
